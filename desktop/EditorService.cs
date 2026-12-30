using System.Diagnostics;
using System.Net.Http.Json;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

namespace SubStudio;

internal sealed class EditorService(Uri address) : IDisposable
{
    sealed record Health(string Service, string? Installation);
    internal static readonly string Data = Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "SubStudio");
    static readonly string Home = File.Exists(Path.Combine(AppContext.BaseDirectory, "app", "server.py"))
        ? Path.Combine(AppContext.BaseDirectory, "app") : AppContext.BaseDirectory;

    static string ServiceId()
    {
        using var digest = IncrementalHash.CreateHash(HashAlgorithmName.SHA256);
        digest.AppendData(Encoding.UTF8.GetBytes(Path.TrimEndingDirectorySeparator(Home).ToLowerInvariant()));
        foreach (var file in Directory.GetFiles(Home, "*.py").Order(StringComparer.Ordinal))
            digest.AppendData(File.ReadAllBytes(file));
        return Convert.ToHexString(digest.GetHashAndReset()).ToLowerInvariant();
    }

    readonly HttpClient client = new(new SocketsHttpHandler { UseProxy = false, AllowAutoRedirect = false })
    {
        BaseAddress = address,
        Timeout = TimeSpan.FromSeconds(4)
    };

    async Task<bool> IsRunningAsync()
    {
        try
        {
            using var response = await client.GetAsync("health");
            if (response.IsSuccessStatusCode)
            {
                var state = await response.Content.ReadFromJsonAsync<Health>();
                if (state?.Service == "SubStudio")
                {
                    if (state.Installation != ServiceId())
                        throw new InvalidOperationException("正在运行其他版本或目录的 SubStudio。请保存并关闭原编辑服务后再启动。");
                    return true;
                }
            }
        }
        catch (HttpRequestException ex) when (ex.HttpRequestError == HttpRequestError.ConnectionError)
        {
            return false;
        }
        catch (JsonException) { }
        throw new InvalidOperationException($"本机端口 {address.Port} 已被其他程序占用。请关闭占用该端口的程序后重新启动 SubStudio。");
    }

    static ProcessStartInfo Command(string program, params string[] arguments)
    {
        var info = new ProcessStartInfo(program)
        {
            WorkingDirectory = Home,
            UseShellExecute = false,
            CreateNoWindow = true,
            WindowStyle = ProcessWindowStyle.Hidden,
        };
        foreach (var argument in arguments) info.ArgumentList.Add(argument);
        return info;
    }

    static async Task<string> PreparePythonAsync(Action<string> progress)
    {
        string bundled = Path.Combine(Home, "runtime", "python.exe");
        if (File.Exists(bundled)) return bundled;
        if (Home != AppContext.BaseDirectory)
            throw new FileNotFoundException("缺少内置运行环境，请完整解压 SubStudio 压缩包。");
        string runtime = Path.Combine(Data, "runtime");
        string python = Path.Combine(runtime, "Scripts", "python.exe");
        string marker = Path.Combine(runtime, ".substudio-lock");
        string lockFile = Path.Combine(Home, "uv.lock");
        string digest = Convert.ToHexString(SHA256.HashData(await File.ReadAllBytesAsync(lockFile))).ToLowerInvariant();
        if (File.Exists(python) && File.Exists(marker) && File.ReadAllText(marker).Trim() == digest) return python;

        progress("正在准备 SubStudio 的运行环境…");
        var search = (Environment.GetEnvironmentVariable("PATH") ?? "").Split(Path.PathSeparator, StringSplitOptions.RemoveEmptyEntries);
        string? uv = search.Select(dir => Path.Combine(dir.Trim('"'), "uv.exe")).FirstOrDefault(File.Exists);
        if (uv is null)
            throw new FileNotFoundException("未找到 uv.exe。请安装 uv，或将它所在的目录添加到 PATH，然后重新打开 SubStudio。");

        var sync = Command(uv, "sync", "--frozen");
        sync.Environment["UV_PROJECT_ENVIRONMENT"] = runtime;
        sync.RedirectStandardError = true;
        sync.StandardErrorEncoding = Encoding.UTF8;
        using var process = Process.Start(sync)!;
        string diagnostics = await process.StandardError.ReadToEndAsync();
        await process.WaitForExitAsync();
        if (process.ExitCode != 0 || !File.Exists(python))
            throw new InvalidOperationException($"uv 安装运行环境失败（退出码 {process.ExitCode}）。\n{diagnostics.Trim()}");
        await File.WriteAllTextAsync(marker, digest);
        return python;
    }

    internal async Task StartAsync(Action<string> progress)
    {
        if (await IsRunningAsync()) return;
        if (!File.Exists(Path.Combine(Home, "server.py")))
            throw new FileNotFoundException("未找到编辑器文件，请完整解压并从 SubStudio 目录启动。");
        string python = await PreparePythonAsync(progress);
        progress("正在连接蓝图编辑服务…");
        using var process = Process.Start(Command(python, "-E", "-s", "-B", "-X", "utf8", "server.py", "--idle", "600"))!;
        var elapsed = Stopwatch.StartNew();
        while (elapsed.Elapsed < TimeSpan.FromSeconds(30))
        {
            await Task.Delay(200);
            if (await IsRunningAsync()) return;
            if (process.HasExited)
                throw new InvalidOperationException($"蓝图编辑服务退出（退出码 {process.ExitCode}）。请在 {Home} 目录打开 PowerShell，运行以下命令查看原因。\n\n& \"{python}\" -B -X utf8 server.py --idle 600");
        }
        throw new TimeoutException($"在 30 秒内未能连接 {address}。请检查本地服务和端口。");
    }

    public void Dispose() => client.Dispose();
}
