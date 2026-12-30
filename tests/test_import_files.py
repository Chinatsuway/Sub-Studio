import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from installation import BASE


class ImportFilesTests(unittest.TestCase):
    def test_files_and_dropped_campaign_folders(self):
        from renderer import browser_session

        folder = Path(self.enterContext(TemporaryDirectory())) / "联机存档"
        folder.mkdir()
        for i in range(120):
            (folder / f"{i}.txt").touch()
        character = folder / "战役_CharacterData.xml"
        character.touch()
        (folder / "战役.save.bk0").touch()
        sub = folder / "艇.sub"
        sub.touch()
        nested = folder / "存档"
        nested.mkdir()
        save = nested / "战役.SAVE"
        save.write_bytes(b"campaign")

        browser = self.enterContext(browser_session())
        page = self.enterContext(browser.new_page())
        page.route(
            "http://127.0.0.1/",
            lambda route: route.fulfill(
                content_type="text/html",
                body='<input id="files" type="file" multiple><input id="folder" type="file" webkitdirectory>',
            ),
        )
        page.route(
            "http://127.0.0.1/import-files.js",
            lambda route: route.fulfill(
                path=BASE / "web/import-files.js", content_type="application/javascript"
            ),
        )
        page.goto("http://127.0.0.1/")
        page.evaluate("""async () => {
          const {pickFile,dropFile} = await import('./import-files.js')
          window.dropPart = () => {
            const data = new DataTransfer()
            data.setData('application/x-substudio', 'junctionbox')
            return dropFile(data)
          }
          window.pick = input => {
            try { return pickFile(input.files, input.webkitdirectory)?.name ?? null }
            catch(error) { return error.message }
          }
          window.ondragover = event => event.preventDefault()
          window.ondrop = event => {
            event.preventDefault()
            window.result = dropFile(event.dataTransfer).then(f=>f.text(), error=>error.message)
          }
        }""")
        cdp = page.context.new_cdp_session(page)

        def drop(*paths):
            data = dict(items=[], files=[str(path) for path in paths], dragOperationsMask=1)
            for action in ("dragEnter", "dragOver", "drop"):
                cdp.send("Input.dispatchDragEvent", dict(type=action, x=100, y=90, data=data))
            return page.evaluate("window.result")

        error = "请选中一份存档"
        self.assertIsNone(page.evaluate("window.dropPart()"))
        files = page.locator("#files")
        self.assertIsNone(files.evaluate("window.pick"))
        files.set_input_files(sub)
        self.assertEqual(files.evaluate("window.pick"), sub.name)
        files.set_input_files([save, character])
        self.assertEqual(files.evaluate("window.pick"), error)
        directory = page.locator("#folder")
        directory.set_input_files(folder)
        self.assertEqual(directory.evaluate("window.pick"), save.name)
        self.assertEqual(drop(save), "campaign")
        self.assertEqual(drop(folder), "campaign")
        self.assertEqual(drop(save, character), error)
        self.assertEqual(drop(folder, sub), error)

        extra = folder / "第二份.save"
        extra.touch()
        directory.set_input_files(folder)
        self.assertEqual(directory.evaluate("window.pick"), error)
        self.assertEqual(drop(folder), error)
        extra.unlink()
        save.unlink()
        directory.set_input_files(folder)
        self.assertEqual(directory.evaluate("window.pick"), error)
        self.assertEqual(drop(folder), error)
        self.assertEqual(drop(nested), error)
