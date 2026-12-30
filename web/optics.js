import * as T from './vendor/three.module.min.js'

const vertex = `
varying vec2 coord;
void main(){
 coord=uv;
 gl_Position=vec4(position.xy,0.,1.);
}`

const fragment = `
uniform sampler2D picture;
uniform sampler2D depth;
uniform vec2 texel;
uniform vec2 lens;
uniform vec2 clipRange;
uniform float plane;
uniform float aperture;
uniform float grain;
uniform float monochrome;
varying vec2 coord;
float noise(vec2 p) {return fract(52.982 * fract(dot(p,vec2(0.06711056,0.00583715))));}
float metric(vec2 p){
  float z=texture2D(depth,p).r;
  return clipRange.x * clipRange.y / (clipRange.y - z * (clipRange.y - clipRange.x));
}
float coc(float d) {
  return clamp(aperture * abs((d - plane)/max(d,0.4)), 0., 16.);
}
void main(){
 vec2 uv=coord;
 float z=metric(uv);
 float n=noise(gl_FragCoord.xy);
 vec4 front=texture2D(picture,uv);
 vec4 col=front;
 float blur=coc(z);
 float ao=0.;
 float valid=0.;
 if(z<clipRange.y*.999 && front.a>.05) {
   float pxSize=texel.y*lens.y*z;
   vec3 vx = vec3(pxSize,0.,metric(uv-vec2(texel.x,0))-z);
   vec3 vy = vec3(0.,pxSize,metric(uv-vec2(0,texel.y))-z);
   vec3 N=normalize(cross(vx,vy));
   vec2 dir=vec2(cos(n*6.2831853),sin(n*6.2831853));
   float radius=clamp(.19/pxSize,2.5,42.);
   for(int i=0;i<14;i++){
     dir=mat2(-.7373688,.6754903,-.6754903,-.7373688)*dir;
     float t=(float(i)+.8)/14.;
     vec2 dp=dir*max(radius*t*t,1.6);
     float zd=metric(uv+dp*texel);
     vec3 diff=vec3(dp*pxSize,z-zd);
     float d=length(diff);
     ao+=max(dot(N,diff)/max(d,.001)-.15,0.)*(1.-smoothstep(.024,.28,d));
     valid+=1.;
   }
 }
 if(aperture>.01 && blur>.25){
   vec2 dir=vec2(cos(n*6.2831853),sin(n*6.2831853));
   float weight=1.;
   for(int i=0;i<22;i++){
     dir=mat2(-.7373688,.6754903,-.6754903,-.7373688)*dir;
     float t=sqrt((float(i)+.5)/22.);
     vec2 tap=uv+dir*texel*blur*t;
     float d=metric(tap);
     float w=mix(.045,1.,step(z-.05,d)+max(0.,step(d,z-.051))*smoothstep(0.,.56,coc(d)/max(blur,.05)));
     col+=texture2D(picture,tap)*w;
     weight+=w;
   }
   col/=weight;
 }
 if(col.a<.003){gl_FragColor=vec4(0.);return;}
 vec3 rgb=col.rgb/max(.001,col.a);
 rgb*=max(.32,1.-ao*3.0/max(valid,1.));
 float lum=dot(rgb,vec3(.27,.67,.06));
 float mask=1.-smoothstep(.19,.52,rgb.r-max(rgb.g,rgb.b));
 rgb=mix(rgb,vec3(lum)*vec3(.969,.986,1.04),mask*monochrome);
 gl_FragColor=vec4(rgb,col.a);
 #include <tonemapping_fragment>
 #include <colorspace_fragment>
 gl_FragColor.rgb+=grain*(n-.5);
 gl_FragColor.rgb*=col.a;
}`

export function optics(renderer) {
  const target = new T.WebGLRenderTarget(1, 1, {
    type: T.HalfFloatType,
    depthTexture: new T.DepthTexture(1, 1, T.UnsignedIntType),
    samples: 4,
  })
  const uniforms = {
    picture: { value: target.texture },
    depth: { value: target.depthTexture },
    texel: { value: new T.Vector2() },
    lens: { value: new T.Vector2() },
    clipRange: { value: new T.Vector2() },
    plane: { value: 1 },
    aperture: { value: 0 },
    grain: { value: 0.018 },
    monochrome: { value: 0.68 },
  }
  const screen = new T.Scene()
  const camera = new T.OrthographicCamera(-1, 1, 1, -1, 0, 1)
  const shader = new T.ShaderMaterial({
    uniforms,
    vertexShader: vertex,
    fragmentShader: fragment,
    depthWrite: false,
    depthTest: false,
  })
  const quad = new T.Mesh(new T.PlaneGeometry(2, 2), shader)
  quad.frustumCulled = false
  screen.add(quad)
  return {
    resize() {
      const { width: w, height: h } = renderer.domElement
      target.setSize(w, h)
      uniforms.texel.value.set(1 / w, 1 / h)
    },
    draw(scene, lens, { focus, blur }) {
      renderer.setRenderTarget(target)
      renderer.render(scene, lens)
      renderer.setRenderTarget(null)
      uniforms.lens.value.set(lens.aspect, 2 * Math.tan((lens.fov * Math.PI) / 360))
      uniforms.clipRange.value.set(lens.near, lens.far)
      uniforms.plane.value = focus
      uniforms.aperture.value = (blur * target.height) / 800
      renderer.render(screen, camera)
    },
    dispose() {
      target.dispose()
      shader.dispose()
      quad.geometry.dispose()
    },
  }
}
