/* Camadas WebGL próprias sobre o MapLibre: focos, fumaça e campos em grade. */
import { mx, my } from './util.js';
function prog(gl, vs, fs) {
  const p = gl.createProgram();
  for (const [t, s] of [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]]) {
    const o = gl.createShader(t); gl.shaderSource(o, '#version 300 es\nprecision highp float;\n' + s); gl.compileShader(o);
    if (!gl.getShaderParameter(o, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(o)); gl.attachShader(p, o);
  }
  gl.linkProgram(p); const u = {}; const n = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS);
  for (let i = 0; i < n; i++) { const a = gl.getActiveUniform(p, i); u[a.name] = gl.getUniformLocation(p, a.name); }
  return { p, u };
}
const mat = a => a.defaultProjectionData?.mainMatrix ?? a;

export class FiresLayer {
  id = 'focos'; type = 'custom'; renderingMode = '2d'; visible = true; t = 0; sel = -1; n = 0; dim = 1;
  onAdd(map, gl) {
    this.map = map; this.gl = gl;
    this.P = prog(gl, `in vec2 a; in float t; in float f; in float k; in float c; uniform mat4 m; uniform float T,z,pr,sel,dim; out float A; out float V; out float S;
      void main(){ float age=(T-t)/60.; V=(age<0.||age>24.||k>1.5)?0.:1.; A=age; S=(sel>=0.&&abs(c-sel)<.5)?1.:0.;
        gl_Position=m*vec4(a,0.,1.); if(V<.5) gl_Position=vec4(9.,9.,9.,1.);
        float fr=exp(-age*1.1); float s=(1.7+min(sqrt(f),26.)*.17)*(.55+z*.17)*(1.+fr*.9); if(k>.5) s*=.72; if(S>.5) s*=1.25; gl_PointSize=clamp(s,1.6,34.)*pr; }`,
      `in float A; in float V; in float S; uniform float dim; out vec4 o; void main(){ float d=length(gl_PointCoord-.5)*2.; if(d>1.) discard;
        float r=clamp(A/24.,0.,1.); vec3 c=mix(vec3(1.,.93,.70),vec3(1.,.62,.20),smoothstep(0.,.14,r)); c=mix(c,vec3(.90,.27,.13),smoothstep(.12,.5,r)); c=mix(c,vec3(.50,.12,.13),smoothstep(.5,1.,r));
        float a=(1.-smoothstep(.35,1.,d))*mix(.95,.42,r)*dim; if(S>.5) a=min(a*1.6,1.); o=vec4(c*a,a*.8); }`);
    this.vao = gl.createVertexArray(); this.buf = gl.createBuffer(); this.upload();
  }
  set(d) { this.d = d; if (this.gl) this.upload(); }
  upload() {
    const { d, gl } = this; if (!d || !gl) return; const n = d.lon.length, A = new Float32Array(n * 6);
    for (let i = 0; i < n; i++) { const j = i * 6; A[j] = mx(d.lon[i]); A[j + 1] = my(d.lat[i]); A[j + 2] = -d.age[i]; A[j + 3] = d.frp[i]; A[j + 4] = d.sus[i] ? 2 : d.geo[d.sat[i]] ? 1 : 0; A[j + 5] = d.cid[i]; }
    this.n = n; this.now = d.now; gl.bindVertexArray(this.vao); gl.bindBuffer(gl.ARRAY_BUFFER, this.buf); gl.bufferData(gl.ARRAY_BUFFER, A, gl.STATIC_DRAW);
    let o = 0; for (const [k, s] of [['a', 2], ['t', 1], ['f', 1], ['k', 1], ['c', 1]]) { const l = gl.getAttribLocation(this.P.p, k); if (l >= 0) { gl.enableVertexAttribArray(l); gl.vertexAttribPointer(l, s, gl.FLOAT, false, 24, o); } o += s * 4; }
    gl.bindVertexArray(null); this.map.triggerRepaint();
  }
  render(gl, a) {
    if (!this.visible || !this.n) return; const { p, u } = this.P; gl.useProgram(p); gl.uniformMatrix4fv(u.m, false, mat(a));
    gl.uniform1f(u.T, Math.min(this.t - this.now, 1800) / 60); gl.uniform1f(u.z, this.map.getZoom()); gl.uniform1f(u.pr, devicePixelRatio); gl.uniform1f(u.sel, this.sel); gl.uniform1f(u.dim, this.dim);
    gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA); gl.disable(gl.DEPTH_TEST); gl.bindVertexArray(this.vao); gl.drawArrays(gl.POINTS, 0, this.n); gl.bindVertexArray(null);
  }
}

export class SmokeLayer {
  id = 'fumaca'; type = 'custom'; renderingMode = '2d'; visible = true; t = 0; only = -1; gain = 1;
  onAdd(map, gl) {
    this.map = map; this.gl = gl;
    this.P = prog(gl, `in vec2 q; in vec4 i; uniform mat4 m; out vec2 v; out float a; void main(){ v=q; a=i.w; gl_Position=m*vec4(i.xy+q*i.z,0.,1.); }`,
      `in vec2 v; in float a; out vec4 o; void main(){ float r=dot(v,v); if(r>1.) discard; float g=(exp(-r*3.2)-.041)*a; o=vec4(vec3(.74,.69,.62)*g,g); }`);
    this.vao = gl.createVertexArray(); gl.bindVertexArray(this.vao); const b = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
    let l = gl.getAttribLocation(this.P.p, 'q'); gl.enableVertexAttribArray(l); gl.vertexAttribPointer(l, 2, gl.FLOAT, false, 0, 0);
    this.ib = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, this.ib); l = gl.getAttribLocation(this.P.p, 'i'); gl.enableVertexAttribArray(l); gl.vertexAttribPointer(l, 4, gl.FLOAT, false, 0, 0); gl.vertexAttribDivisor(l, 1); gl.bindVertexArray(null);
  }
  set(d) { this.d = d; const n = d.h.length; this.A = new Float32Array(n * 4); const s = Float32Array.from(d.q).sort(); this.ref = s[Math.floor(n * .9)] || 1; this.map?.triggerRepaint(); }
  render(gl, a) {
    const d = this.d; if (!this.visible || !d) return; const T = (this.t - d.t0) / 3600, L = d.life, W = L + 1, A = this.A; let n = 0;
    for (let i = 0; i < d.h.length; i++) {
      const g = T - d.h[i]; if (g < 0 || g >= L) continue; if (this.only >= 0 && d.ev[i] !== this.only) continue;
      const k = g | 0, f = g - k, o = (i * W + k) * 2, la = (d.pos[o] * (1 - f) + d.pos[o + 2] * f) / 100, lo = (d.pos[o + 1] * (1 - f) + d.pos[o + 3] * f) / 100, sg = 11 + 3.1 * g, r = sg * 2.1 / (40075 * Math.cos(la * Math.PI / 180));
      const al = Math.min(.3, Math.sqrt(d.q[i] / this.ref) * .24 * Math.pow(15 / (11 + g * 2), .85) * Math.min(1, g / 1.5) * Math.min(1, (L - g) / 8)) * this.gain; if (al < .004) continue;
      A[n++] = mx(lo); A[n++] = my(la); A[n++] = r; A[n++] = al;
    }
    if (!n) return; const { p, u } = this.P; gl.useProgram(p); gl.uniformMatrix4fv(u.m, false, mat(a)); gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA); gl.disable(gl.DEPTH_TEST);
    gl.bindVertexArray(this.vao); gl.bindBuffer(gl.ARRAY_BUFFER, this.ib); gl.bufferData(gl.ARRAY_BUFFER, A.subarray(0, n), gl.DYNAMIC_DRAW); gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, n / 4); gl.bindVertexArray(null);
  }
}

/* Campo em grade com interpolação no espaço e no tempo. frames: Uint8Array [n,h,w]; 255 = sem dado. */
export class FieldLayer {
  id = 'campo'; type = 'custom'; renderingMode = '2d'; visible = false; f = 0; opacity = .8;
  onAdd(map, gl) {
    this.map = map; this.gl = gl;
    this.P = prog(gl, `in vec2 q; uniform mat4 m; uniform vec4 bb; out vec2 w; void main(){ w=mix(bb.xy,bb.zw,q); gl_Position=m*vec4(w,0.,1.); }`,
      `in vec2 w; uniform sampler2D A,B,C; uniform vec4 g; uniform vec2 n; uniform float k,op; out vec4 o;
       void main(){ float lat=(2.*atan(exp((.5-w.y)*6.283185307))-1.570796327)*57.29577951, lon=w.x*360.-180.; vec2 c=(vec2((lon-g.x)/g.z,(lat-g.y)/g.w)+.5)/n;
       if(c.x<0.||c.y<0.||c.x>1.||c.y>1.) discard; vec2 a=texture(A,c).rg,b=texture(B,c).rg; vec2 v=mix(a,b,k); if(v.g<.35) discard; float x=v.r/v.g; vec4 p=texture(C,vec2(clamp(x,.002,.998),.5)); vec2 e=min(c,1.-c)*n; float ed=clamp(min(e.x,e.y)*.8,0.,1.); float al=p.a*op*smoothstep(.35,.7,v.g)*ed; o=vec4(p.rgb*al,al); }`);
    this.vao = gl.createVertexArray(); gl.bindVertexArray(this.vao); const b = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([0, 0, 1, 0, 0, 1, 1, 1]), gl.STATIC_DRAW);
    const l = gl.getAttribLocation(this.P.p, 'q'); gl.enableVertexAttribArray(l); gl.vertexAttribPointer(l, 2, gl.FLOAT, false, 0, 0); gl.bindVertexArray(null);
    this.T = [0, 1, 2].map(() => gl.createTexture()); if (this.d) this.upload();
  }
  set(d) { this.d = d; this.ia = this.ib = -1; if (this.gl) this.upload(); }
  tex(i, w, h, data, f1, f2) { const gl = this.gl; gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, this.T[i]); gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1); gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false); gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false); gl.texImage2D(gl.TEXTURE_2D, 0, f1, w, h, 0, f2, gl.UNSIGNED_BYTE, data); for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v); }
  upload() {
    const s = this.d.pal, P = new Uint8Array(1024);
    for (let i = 0; i < 256; i++) { const x = i / 255; let j = 0; while (j < s.length - 2 && x > s[j + 1][0]) j++; const [a, c] = s[j], [b, e] = s[j + 1], f = Math.max(0, Math.min(1, (x - a) / (b - a))); for (let k = 0; k < 4; k++) P[i * 4 + k] = (c[k] + (e[k] - c[k]) * f) * (k === 3 ? 255 : 1); }
    this.tex(2, 256, 1, P, this.gl.RGBA8, this.gl.RGBA); this.map.triggerRepaint();
  }
  frame(slot, i) { const { d } = this, m = d.w * d.h, o = new Uint8Array(m * 2), s = i * m; for (let j = 0; j < m; j++) { const v = d.frames[s + j]; if (v !== 255) { o[j * 2] = v; o[j * 2 + 1] = 255; } } this.tex(slot, d.w, d.h, o, this.gl.RG8, this.gl.RG); }
  render(gl, a) {
    const d = this.d; if (!this.visible || !d) return; const f = Math.max(0, Math.min(d.n - 1, this.f)), i = Math.min(f | 0, d.n - 1), j = Math.min(i + 1, d.n - 1);
    if (this.ia !== i) { this.frame(0, i); this.ia = i; } if (this.ib !== j) { this.frame(1, j); this.ib = j; }
    const { p, u } = this.P; gl.useProgram(p); gl.uniformMatrix4fv(u.m, false, mat(a)); this.T.forEach((t, k) => { gl.activeTexture(gl.TEXTURE0 + k); gl.bindTexture(gl.TEXTURE_2D, t); });
    gl.uniform1i(u.A, 0); gl.uniform1i(u.B, 1); gl.uniform1i(u.C, 2); gl.uniform4f(u.g, d.lon0, d.lat0, d.dx, d.dy); gl.uniform2f(u.n, d.w, d.h); gl.uniform1f(u.k, f - i); gl.uniform1f(u.op, this.opacity);
    gl.uniform4f(u.bb, mx(d.lon0 - d.dx / 2), my(d.lat0 - d.dy / 2), mx(d.lon0 + (d.w - .5) * d.dx), my(d.lat0 + (d.h - .5) * d.dy));
    gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA); gl.disable(gl.DEPTH_TEST); gl.bindVertexArray(this.vao); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4); gl.bindVertexArray(null); gl.activeTexture(gl.TEXTURE0);
  }
}
