import unittest

from tests import test_instruments as instruments


@unittest.skipIf(
    getattr(instruments.InstrumentTests, "__unittest_skip__", False), "需要本机游戏。"
)
class NativePowerHudTests(unittest.TestCase):
    setUpClass = classmethod(instruments.InstrumentTests.setUpClass.__func__)
    setUp = instruments.InstrumentTests.setUp
    wait_for_workspace = instruments.InstrumentTests.wait_for_workspace
    window = instruments.InstrumentTests.window
    state = instruments.InstrumentTests.state
    call = instruments.InstrumentTests.call
    use = instruments.InstrumentTests.use
    unit = instruments.InstrumentTests.unit
    edit = instruments.InstrumentTests.edit
    inspect = instruments.InstrumentTests.inspect
    wait_state = instruments.InstrumentTests.wait_state

    def test_original_reactor_and_capacitor_textures_in_paired_windows(self):
        p = self.page
        revision = self.state()["revision"]
        self.use(267, 152)
        left, right = self.unit(267), self.unit(152)
        p.evaluate(
            "Promise.all(Object.values(document.querySelector('.reactor-ui').closest('.instrument').reactorHud.atlas).map(s=>s.image.decode()))"
        )
        p.wait_for_timeout(60)
        surfaces = left.locator("[data-dial], [data-reactor-temp], [data-reactor-graph]")
        self.assertEqual(surfaces.count(), 4)
        self.assertTrue(
            surfaces.evaluate_all("""els=>els.every(e=>e.getContext('2d')
            .getImageData(0,0,e.width,e.height).data.some((x,i)=>i%4===3&&x>0))""")
        )
        self.assertEqual(left.locator(".fuel-cell").count(), 4)
        self.assertEqual(left.locator(".fuel-cell .slot-guide, .fuel-cell canvas").count(), 4)
        for control in left.locator("[data-control=temperature_boost]").all():
            self.assertIn("/hud/", control.evaluate("e=>getComputedStyle(e).backgroundImage"))
        self.assertIn(
            "/hud/",
            right.locator("[data-battery-gauge]").evaluate("e=>getComputedStyle(e).borderImageSource"),
        )
        self.assertEqual(right.locator(".battery-bands i").count(), 2)
        self.assertEqual(self.state()["revision"], revision)
        auto = left.locator("[data-control=auto]")
        fission = left.locator("[data-control=set_fissionrate]")
        self.assertTrue(auto.is_disabled())
        self.assertTrue(fission.is_disabled())
        with self.edit():
            left.locator("[data-control=power_on]").click()
        self.assertTrue(fission.is_enabled())
        with self.edit():
            auto.click()
        self.assertEqual(auto.get_attribute("aria-pressed"), "true")
        self.assertTrue(fission.is_disabled())
        self.call("undo")
        self.call("undo")
        self.assertFalse(self.state()["dirty"])

    def test_saved_reactor_targets_and_capacitor_rate_are_separate_from_readings(self):
        self.call(
            "edit",
            dryRun=False,
            operations=[
                dict(
                    op="set",
                    id=267,
                    component="Reactor",
                    attrs=dict(PowerOn=True, FissionRate=21, TurbineOutput=32, CurrPowerConsumption=-625.8),
                ),
                dict(op="set", id=152, component="PowerContainer", attrs=dict(CurrPowerConsumption=45)),
            ],
        )
        self.use(267, 152)
        left, right = self.unit(267), self.unit(152)
        for control in [
            left.locator("[data-control=set_fissionrate]"),
            left.locator("[data-control=set_turbineoutput]"),
            right.locator("[data-control=set_rate]"),
        ]:
            with self.edit():
                control.press("End")
        self.call("save", name="仪表读数")
        projects = self.call("library", source="project")["items"]
        project = next(row for row in projects if row["name"] == "仪表读数")
        self.call("open", key=project["key"])
        self.use(267, 152)
        reactor = next(c["attrs"] for c in self.inspect(267)["components"] if c["name"] == "Reactor")
        self.assertEqual(float(reactor["TargetFissionRate"]), 100)
        self.assertEqual(float(reactor["TargetTurbineOutput"]), 100)
        self.assertEqual(float(reactor["FissionRate"]), 21)
        self.assertEqual(float(reactor["TurbineOutput"]), 32)
        self.assertEqual(left.locator("[data-read=power]").text_content(), "625")
        self.assertEqual(right.locator("[data-read=load]").text_content(), "45")
        self.assertEqual(right.locator("[data-read=rate]").text_content(), "100")
