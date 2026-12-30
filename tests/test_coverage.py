import json
import subprocess
import unittest
from pathlib import Path
from textwrap import dedent

from blueprint import DEFAULT_GAME, decode
from catalog import Catalog
from scene import Scene
from tests.js_runtime import NODE


class CoverageTests(unittest.TestCase):
    def module(self, script, data=None):
        start = """
            import {strict as assert} from 'node:assert'
            import {readFileSync} from 'node:fs'
            import {analyzeCoverage,isWeaponTurret,mountChoices} from './web/coverage.js'
            import {shadowGeometry,wallSegments} from './web/light-shadows.js'
            function layout(items, options={}) {
              const prefabs={
                gun:{tags:'turret',scale:1,turret:{barrelPos:[8,8],rotationLimits:[-45,45],
                     firingOffset:[0,-10],aiRange:3500,...options.gun}},
                hull:{hasBody:true,scale:1,maxHealth:100,castShadow:false,...options.hull},
                door:{door:{isOpen:false},scale:1}
              }
              return {scene:{entities:items}, prefabs, children:options.children || []}
            }
            function turret(id,limits=[-45,45],x=0,y=0) {
              return {kind:'Item',key:'gun',id,rect:[x-8,y+8,16,16],attrs:{},
                      turret:{limits,barrelPos:[8,8],scale:1,baseRotation:0},components:[]}
            }
            function wall(id,rect=[100,20,10,40],attrs={}) {
              return {kind:'Structure',id,rect,key:'hull',attrs,components:[]}
            }
            const report = (items,options) => analyzeCoverage(layout(items,options)).report
            const arc = (items,options) => report(items,options).turrets[0]
        """
        subprocess.run(
            [NODE, "--input-type=module", "-e", dedent(start) + dedent(script)],
            cwd=Path(__file__).resolve().parents[1],
            check=True,
            input=json.dumps(data).encode("utf8"),
        )

    def test_wrapped_arc_and_nearest_obstruction(self):
        self.module("""
            const gun=turret(1,[315,405])
            const far=wall(3,[200,20,10,40])
            const shot=arc([gun,far,wall(2)])
            assert.deepEqual(shot.clear, [[315,348.69],[371.31,405]])
            assert.equal(shot.clearDegrees,67.38)
            assert.deepEqual(shot.blocked,[{from:348.69,to:371.31,by:2,distance:90}])
            assert.deepEqual(shot.muzzles,[[10,0]])
            assert.deepEqual(arc([gun,far],{gun:{aiRange:100}}).blocked,[])
            const blind=report([gun,far,wall(2)]).blindSpots
            assert(blind.some(s=>s.blocked.some(b=>b.id===1 && b.by===2)))
            assert(blind.some(s=>s.outsideArc.includes(1)))
            const thin=arc([gun,wall(4,[2728,31,8,1])])
            assert.equal(thin.blocked[0].by,4)
        """)

    def test_walls_are_physical_not_light_masks(self):
        self.module("""
            const turret1=turret(1)
            const body=wall(2)
            const {prefabs}=layout([body])
            assert.equal(wallSegments(body,prefabs.hull).length,1)
            assert.equal(shadowGeometry([body],prefabs,{}).boxes.length,0)
            assert.equal(arc([turret1,body]).blocked[0].by,2)
            for(const edit of [{platform:true},{stairDirection:'left'},{hasBody:false}])
              assert.equal(arc([turret1,body],{hull:edit}).blocked.length,0)
            body.attrs.DisableCollision='true'
            assert.equal(arc([turret1,body]).blocked.length,0)
            delete body.attrs.DisableCollision
            body.disabled=true
            assert.equal(arc([turret1,body]).blocked.length,0)
            const broken=wall(3,[100,48,16,192])
            broken.components=[{name:'section',attrs:{i:0,damage:100}}]
            assert.equal(arc([turret(1,[0,0]),broken]).blocked.length,0)
            broken.components[0].attrs.damage=99
            assert.equal(arc([turret(1,[0,0]),broken]).blocked[0].by,3)
            const door={...body,disabled:false,kind:'Item',key:'door',components:[{name:'Door',attrs:{IsOpen:'True'}}]}
            assert.equal(arc([turret1,door]).blocked.length,0)
            door.components[0].attrs.IsOpen='False'
            assert.equal(arc([turret1,door]).blocked[0].by,2)
        """)

    def test_rotated_body_and_barrel_offsets(self):
        self.module("""
            const gun=turret(1,[0,0])
            const plate=wall(2,[100,24,20,48],{Rotation:90,Scale:0.5})
            const options={hull:{bodyWidth:24, bodyHeight:96, bodyOffset:[0,40]}}
            const swung=arc([gun,plate],options)
            assert.equal(swung.blocked[0].distance,96)
            plate.attrs.flippedx='true'
            assert.equal(arc([gun,plate],options).blocked[0].distance,56)
            gun.turret.scale=0.5
            gun.turret.baseRotation=90
            gun.turret.barrelPos=[24,16]
            gun.turret.limits=[90,90]
            const vertical=arc([gun,wall(3,[-20,-100,40,10])])
            assert.deepEqual(vertical.pivot,[0,-4])
            assert.deepEqual(vertical.muzzles,[[0,-9]])
            assert.equal(vertical.blocked[0].distance,91)
            const fixed=arc([gun],{gun:{fixedFiringPos:[16,4]}})
            assert.deepEqual(fixed.limits,[0,0])
            assert.deepEqual(fixed.muzzles,[[6,0]])
            assert(fixed.fixed)
        """)

    def test_muzzle_clears_base_and_double_barrel_is_one_weapon(self):
        self.module("""
            const gun=turret(1,[0,0])
            assert.equal(arc([gun,wall(2,[1,10,5,20])]).blocked.length,0)
            assert.equal(arc([gun,wall(2,[8,10,8,20])]).blocked[0].distance,0)
            const double={gun:{firingOffset:[10,0],alternatingFiringOffset:true}}
            const shot=arc([gun,wall(3,[90,-9,20,2])],double)
            assert.deepEqual(shot.muzzles,[[0,-10],[0,10]])
            assert.equal(shot.partial[0].by,3)
            assert.equal(shot.blocked.length,0)
            gun.turret.limits=[0,360]
            const one=report([gun],double)
            assert.equal(one.coveredPercent,100)
            assert.equal(one.overlapPercent,0)
            gun.components=[{name:'Turret',attrs:{FiringOffset:'0,-200'},loaded:{FiringOffset:'0,-122'}}]
            assert.deepEqual(arc([gun]).muzzles,[[-122,0]])
        """)

    def test_scope_preview_overlap_and_blind_areas(self):
        self.module("""
            const a=turret(1,[0,360]), b=turret(2,[0,360])
            const view=layout([a,b])
            const both=analyzeCoverage(view)
            assert.deepEqual(both.report.overlap,[[0,360]])
            assert.equal(both.report.overlapPercent,100)
            assert.equal(analyzeCoverage(view,[2]).report.overlapPercent,0)
            const single=report([a],{gun:{aiRange:100}})
            assert.equal(single.blindPercent,100)
            assert.deepEqual(single.blindSpots[0].outOfRange,[1])
            const child={scope:0,pos:[100,0],entities:[wall(1,[0,20,10,40])]}
            const pair=arc([a],{children:[child]})
            assert.equal(pair.blocked[0].by,'0:1')
            view.scene.entities.push(wall(4))
            view.preview=wall(4,[6000,20,10,40])
            assert.equal(analyzeCoverage(view,[1]).report.coveredPercent<100,true)
            assert.equal(analyzeCoverage(view,[1]).report.turrets[0].blocked.length,0)
            view.preview=null
            assert.equal(analyzeCoverage(view,[1]).report.turrets[0].blocked[0].by,4)
            view.transformed={entities:[b]}
            assert.equal(analyzeCoverage(view,[1]),null)
            for(const tag of ['turret,hardpoint','searchlight','engine','camera','depthchargelauncher']){
                assert(!isWeaponTurret(a,{turret:{},tags:tag}))
            }
            assert.equal(analyzeCoverage(layout([{...a,disabled:true},{...b,parent:3}])),null)
        """)

    def test_hardpoint_rules_match_the_loaded_equipment(self):
        self.module("""
            const e={...turret(5),key:'mount',rect:[24,80,16,16]}
            const view=layout([e])
            const definition=(id,group,options={})=>({
              kind:'Item',identifier:id,name:id,scale:1,width:16,height:16,package:'fixture',
              tags:id==='mount'?'turret,hardpoint':'turret',
              turret:{barrelPos:[8,8],rotationLimits:[0,90],firingOffset:[0,-4],swap:{
                group,origin:[8,8],size:[16,16],blockedTypes:[],overrides:{},allowRotation:true,
                canBuy:id!=='mount',uninstall:'mount',requiredFactions:[],factionNames:[],...options}}
            })
            Object.assign(view.prefabs,{
              mount:definition('mount','small'),
              upgrade:definition('upgrade','small',{requiredFactions:['descendants','none'],factionNames:['嫡裔','无派系']}),
              large:definition('large','large'),
              bought:definition('bought','small',{canBuy:false}),
              locked:definition('locked','small',{blockedTypes:['player']}),
              light:{...definition('light','small'),tags:'searchlight'},
            })
            const [slot]=mountChoices(view)
            assert.deepEqual(slot.choices.map(c=>c.key),['upgrade'])
            assert.deepEqual(slot.choices[0].factionNames,['嫡裔','无派系'])
            assert.throws(()=>analyzeCoverage(view,[],{5:'large'}))
            assert.throws(()=>analyzeCoverage(view,[],{99:'upgrade'}))
            assert.throws(()=>analyzeCoverage(view,[],{5:'light'}))
            e.attrs.AvailableSwaps='bought,upgrade'
            const allowed=mountChoices(view)[0].choices
            assert.equal(allowed.length,2)
            assert.deepEqual(allowed[0].requiredFactions,[])
            for (const attrs of [{AllowSwapping:'False'},{NonInteractable:'True'},{NonPlayerTeamInteractable:'True'}]){
              e.attrs=attrs
              assert.deepEqual(mountChoices(view),[])
              assert.equal(analyzeCoverage(view),null)
            }
        """)

    @unittest.skipUnless((DEFAULT_GAME / "Content/Submarines/Dugong.sub").is_file(), "未找到本机游戏")
    def test_stock_ships_include_weapons_and_attached_obstacles(self):
        catalog = Catalog(DEFAULT_GAME, regular_paths=[])
        examples = {}
        for name in ("Dugong", "Kastrull", "Typhon2", "Berilia"):
            scene = Scene(decode((DEFAULT_GAME / "Content/Submarines" / f"{name}.sub").read_bytes()), catalog)

            def physical(items):
                return [
                    e
                    for e in items
                    if e["kind"] in ("Structure", "Hull")
                    or e.get("turret")
                    or catalog.prefabs.get(e["key"], {}).get("door")
                ]

            hull = physical(scene.entities.values())
            children = [
                dict(scope=s["scope"], pos=s["pos"], entities=physical(s["entities"])) for s in scene.attached
            ]
            keys = {e["key"] for source in [hull] + [s["entities"] for s in children] for e in source}
            keys.update(k for k, prefab in catalog.prefabs.items() if prefab.get("turret"))
            examples[name] = dict(
                scene=dict(entities=hull),
                children=children,
                prefabs={k: catalog.prefabs[k] for k in keys if k in catalog.prefabs},
            )
        self.module(
            """
            const {Dugong,Kastrull,Typhon2,Berilia}=JSON.parse(readFileSync(0,"utf8"))
            const original=JSON.stringify(Dugong)
            const a=analyzeCoverage(Dugong)
            assert.deepEqual(a.report.turrets.map(t=>t.id).sort(),[4,6])
            assert.equal(a.report.blind.length,a.report.blindSpots.length)
            assert(a.report.turrets.find(t=>t.id===6).blocked.some(hit=>hit.by===80))
            const m=mountChoices(Dugong)[0]
            assert.equal(m.id,2)
            assert.equal(m.size,'small')
            assert(m.choices.some(q=>q.key==='coilgun'))
            assert(!m.choices.some(q=>q.key==='railgun'))
            const trial=analyzeCoverage(Dugong,[2],{2:'coilgun'})
            const installed=trial.report.turrets.find(t=>t.hypothetical)
            assert.equal(installed.mountId,2)
            assert.deepEqual(installed.rect,[640,281,124,124])
            assert.deepEqual(installed.pivot,[703,240])
            assert.deepEqual(installed.limits,Dugong.scene.entities.find(e=>e.id===2).turret.limits)
            assert.deepEqual(trial.bounds,a.bounds)
            assert.deepEqual(trial.report.origin,a.report.origin)
            assert(trial.report.coveredPercent>a.report.coveredPercent)
            assert.equal(JSON.stringify(Dugong),original)
            const empty=structuredClone(Dugong.scene.entities.find(e=>e.id===2))
            const view={scene:{entities:[empty]},prefabs:Dugong.prefabs}
            assert.equal(analyzeCoverage(view).report.blindPercent,100)
            empty.turret.baseRotation=90
            empty.attrs.Scale='1'
            empty.rect=[640,213,256,84]
            const flipped=()=>analyzeCoverage(view,undefined,{2:'coilgun'}).report.turrets[0]
            assert.deepEqual(flipped().rect,[697,258,248,248])
            assert.deepEqual(flipped().pivot,[863,132])
            empty.attrs.FlippedX='True'
            assert.deepEqual(flipped().pivot,[863,136])
            const large=mountChoices(Berilia)[0]
            assert.equal(large.size,'large')
            assert(!large.choices.some(q=>q.key==='coilgun'))
            const paired=analyzeCoverage(Berilia,[],{[large.id]:'doublecoilgun'})
            const double=paired.report.turrets.find(t=>t.hypothetical)
            assert.deepEqual(double.rect,[1807,829,252,252])
            assert.equal(double.muzzles.length,2)
            const drone=analyzeCoverage(Kastrull)
            assert(drone.report.turrets.some(t=>t.blocked.some(hit=>String(hit.by).startsWith("0:"))))
            const typhon=analyzeCoverage(Typhon2)
            assert(typhon.report.overlapPercent>0 && typhon.report.blindPercent>0)
            for(const {report,bounds} of [a,drone,typhon]){
              assert(Math.abs(report.coveredPercent+report.blindPercent-100)<0.01)
              assert(report.overlapPercent<=report.coveredPercent)
              for(const t of report.turrets){
                const [x,y,w,h]=bounds,[px,py]=t.pivot
                assert(px>=x && px<=x+w && py<=y && py>=y-h)
              }
            }
        """,
            examples,
        )
