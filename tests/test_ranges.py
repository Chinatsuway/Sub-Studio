import subprocess
import unittest
from pathlib import Path
from types import SimpleNamespace
from xml.etree import ElementTree as ET

from device_ranges import device_ranges
from edits import _component
from tests.js_runtime import NODE


class DeviceRangeTests(unittest.TestCase):
    def read(self, source, saved="", override=False):
        prefab = ET.fromstring(f"<Item>{source}</Item>")
        item = ET.fromstring(f"<Item>{saved}</Item>")
        catalog = SimpleNamespace(definitions={"part": prefab})
        return device_ranges(item, dict(key="part", isOverride=override), catalog)

    def test_sensor_defaults_limits_and_offsets(self):
        source = '<MotionSensor range="75"/>'
        item = ET.Element("Item")
        sensor = _component(item, ET.fromstring(source))
        self.assertEqual(
            (sensor.get("RangeX"), sensor.get("RangeY"), sensor.get("Range")), ("75", "75", None)
        )
        saved = '<MotionSensor RangeX="2500" RangeY="80" DetectOffset="-20,100"/>'
        measurement = self.read(source, saved)["MotionSensor"][0]
        self.assertEqual(measurement, dict(RangeX=1000, RangeY=80, DetectOffset=[-20, 80]))
        inherited = self.read(source, saved, override=True)["MotionSensor"][0]
        self.assertEqual(inherited, dict(RangeX=1000, RangeY=80, DetectOffset=[0, 0]))

    def test_trigger_areas_and_nested_component_indices(self):
        source = """
            <Trigger x="-8" y="-10" width="0" height="20"/>
            <TriggerComponent width="180" height="50" bodyoffset="10,-6"/>
            <TriggerComponent radius="60"/>
            <Powered><TriggerComponent radius="55"/></Powered>
            <EntitySpawnerComponent SpawnAreaShape="Circle" SpawnAreaRadius="150"/>
        """
        result = self.read(source, '<TriggerComponent/><TriggerComponent Radius="320"/>')
        self.assertEqual(result["Trigger"], [[-8, -10, 0, 20]])
        a, b, c = result["TriggerComponent"]
        self.assertEqual((a["Width"], a["Height"], a["BodyOffset"]), (180, 50, [10, -6]))
        self.assertEqual((b["Radius"], c["Radius"], c["readOnly"]), (320, 55, True))
        spawn = result["EntitySpawnerComponent"][0]
        self.assertEqual((spawn["SpawnAreaShape"], spawn["SpawnAreaRadius"]), ("Circle", 150))
        self.assertTrue(spawn["OnlySpawnWhenCrewInRange"])
        self.assertEqual(spawn["CrewAreaBounds"], [500, 500])

    def test_engine_and_transmission_use_game_override_rules(self):
        source = """
            <Engine PropellerPos="-320,0"><PropellerDamage damagerange="60"/></Engine>
            <ElectricalDischarger Range="500"/>
            <WifiComponent Range="20000"/>
        """
        saved = """
            <Engine PropellerPos="-500,100" DisablePropellerDamage="true"/>
            <ElectricalDischarger Range="400" RaycastRange="120"/>
            <WifiComponent Range="800"/>
        """
        current = self.read(source, saved)
        inherited = self.read(source, saved, override=True)
        self.assertEqual(current["Engine"][0]["PropellerPos"], [-500, 100])
        self.assertEqual(
            inherited["Engine"][0], dict(PropellerPos=[-320, 0], DamageRange=60, DisablePropellerDamage=False)
        )
        self.assertEqual(current["ElectricalDischarger"][0], dict(Range=400, RaycastRange=120))
        self.assertEqual(inherited["ElectricalDischarger"][0], dict(Range=500, RaycastRange=0))
        self.assertEqual(inherited["WifiComponent"][0]["Range"], 800)

    def test_canvas_grips_and_focus(self):
        script = """
            import { strict as assert } from 'node:assert'
            import { rangeGuide, adjustRange, rangeBounds } from './web/ranges.js'
            const p={scale:0.5}
            const view={prefabs:{part:p}, w:1200,h:880,zoom:2,screen:(x,y)=>[600+2*x,440-2*y]}
            const item={kind:'Item',id:1,key:'part',rect:[-10,10,20,20],attrs:{flippedx:'true',Rotation:90}}
            function drag(e, suffix, dx, dy) {
              const h=rangeGuide(view,e).find(h=>h.key.endsWith(suffix))
              const target=[(h.pt[0]-600)/2 + dx,(440-h.pt[1])/2+dy]
              return adjustRange(view,e,h,target,{}).operations[0]
            }
            const detector={...item,ranges:{MotionSensor:[{RangeX:100,RangeY:80,DetectOffset:[-50,5]}]}}
            assert.deepEqual(rangeBounds(detector,p),[-50,85,200,160])
            assert.deepEqual(drag(detector,':move',10,20).attrs.DetectOffset,[-60,25])
            assert.deepEqual(drag(detector,':x1',-90,0).attrs,{RangeX:10,DetectOffset:[-10,5]})
            const engine={...item,ranges:{Engine:[{PropellerPos:[-100,0],DamageRange:20}]}}
            assert.deepEqual(drag(engine,':move',5,-10).attrs.PropellerPos,[-120,10])
            const radio={...item,ranges:{WifiComponent:[{Range:20000}]}}
            assert.equal(rangeBounds(radio,p),null)
            const grip=rangeGuide(view,radio)[0]
            assert(Math.abs(drag(radio,':radius',-(grip.pt[0]-600)/4,0).attrs.Range-10000)<=1)
            const exit={kind:'WayPoint',id:2,rect:[-8,8,16,16],attrs:{spawn:'ExitPoint',exitpointsize:'80,40'}}
            assert.deepEqual(drag(exit,':x1',10,0).attrs.exitpointsize,[100,40])
            const lamp={...item,identifier:'lamp',components:[{name:'LightComponent',index:0,effective:{range:180}}]}
            p.lights=[{on:true,color:[255,255,255,120],range:800,texture:{origin:[0.5,0.5]},offset:[10,0]}]
            assert.equal(rangeBounds(lamp,p),null)
            assert.deepEqual(rangeBounds(lamp,p,true),[-180,185,360,360])
            view.lighting=true
            assert.equal(drag(lamp,':radius',-20,0).attrs.Range,160)
            assert.equal(drag(lamp,':radius',5000,0).attrs.Range,4096)
            lamp.components[0].effective.on=false
            assert.deepEqual(rangeGuide(view,lamp),[])
        """
        subprocess.run(
            [NODE, "--input-type=module", "-e", script],
            cwd=Path(__file__).resolve().parents[1],
            check=True,
        )
