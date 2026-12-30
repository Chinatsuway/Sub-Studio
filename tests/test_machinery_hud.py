import subprocess
import unittest
from pathlib import Path
from textwrap import dedent

from tests.js_runtime import NODE


class MachineryHudTests(unittest.TestCase):
    def run_module(self, checks):
        preamble = """
            import { strict as assert } from 'node:assert'
            import { machineryPanel } from './web/machinery-hud.js'
            const sliders = []
            const controls = {
              read: key => key,
              slider: (label,key,pin,min,max,step) => {sliders.push([pin,min,max,step]); return ''}
            }
            const render = (kind, item={}, attrs={}) => machineryPanel(kind, item, attrs, controls)
        """
        subprocess.run(
            [NODE, "--input-type=module", "-e", dedent(preamble) + dedent(checks)],
            cwd=Path(__file__).resolve().parents[1],
            check=True,
        )

    def test_drive_controls_use_twenty_steps(self):
        self.run_module("""
            const pump=render('pump')
            assert.match(pump,/data-control="set_active"/)
            assert.match(pump,/泵出.*泵入/)
            assert.match(render('engine'),/后退.*前进/)
            assert.match(render('engine', {}, {allowbackwardsthrust:'false'}),/停止.*前进/)
            assert.deepEqual(sliders, [
               ['set_speed',-100,100,10],['set_force',-100,100,10],['set_force',0,100,5]
            ])
        """)

    def test_power_distributor_uses_original_connected_group_indices(self):
        self.run_module("""
            const item = {
              components:[{name:'PowerDistributor',groups:['第一路','指挥室 & 灯光']}],
              pins:[{name:'set_supply_ratio_0'},{name:'set_supply_ratio_1'},
                    {name:'power_out_0',power:true,direction:'output',wires:[]},
                    {name:'power_out_1',power:true,direction:'output',wires:[7]}]
            }
            const panel=render('powerdistributor', item)
            assert.match(panel,/value="指挥室 &amp; 灯光"/)
            assert.match(panel,/data-group-name="1"/)
            assert.deepEqual(sliders,[['set_supply_ratio_1',0,100,5]])
            for(const kind of ['powertransfer','relaycomponent']){
              const body=render(kind)
              assert.equal((body.match(/data-lamp=/g)||[]).length,3)
              assert.equal((body.match(/data-read=/g)||[]).length,2)
            }
        """)
