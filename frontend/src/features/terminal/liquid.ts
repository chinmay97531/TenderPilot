// One full-screen triangle. Its transparent surface leaves the SVG ribbons visible.
export function mountLiquid(canvas: HTMLCanvasElement) {
  const gl = canvas.getContext('webgl', {
    alpha: true,
    antialias: false,
    powerPreference: 'low-power',
    failIfMajorPerformanceCaveat: true,
  });
  if (!gl) return;
  const program = gl.createProgram();
  if (!program) return;
  function attach(type: number, src: string) {
    const shader = gl!.createShader(type);
    if (!shader) return;
    gl!.shaderSource(shader, src);
    gl!.compileShader(shader);
    gl!.attachShader(program!, shader);
    gl!.deleteShader(shader);
  }
  attach(
    gl.VERTEX_SHADER,
    'attribute vec2 p; varying vec2 uv; void main(){uv=(p+1.)*.5;gl_Position=vec4(p,0.,1.);}',
  );
  attach(
    gl.FRAGMENT_SHADER,
    `precision mediump float;
 varying vec2 uv; uniform float t; uniform vec2 pointer;
 void main(){
 vec2 p=uv;
 float w=.14*sin(6.*p.x+t)+.06*cos(10.*p.x-t*.7)+.19*exp(-10.*distance(p,pointer));
 float d=p.y-.27-w;
 float intensity=.24*exp(-9.*abs(d))+.32*exp(-125.*abs(d))+.12*exp(-20.*abs(d+.07));
 vec3 color=mix(vec3(.19,.38,1.),vec3(.65,.2,1.),.5+.5*sin(6.*p.x+t));
 gl_FragColor=vec4(color,1.)*intensity*smoothstep(.04,.74,p.x);
 }`,
  );
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
    gl.deleteProgram(program);
    return;
  }
  const buffer = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  gl.useProgram(program);
  const pos = gl.getAttribLocation(program, 'p');
  gl.enableVertexAttribArray(pos);
  gl.vertexAttribPointer(pos, 2, gl.FLOAT, false, 0, 0);
  const time = gl.getUniformLocation(program, 't'),
    pointer = gl.getUniformLocation(program, 'pointer');
  let frame = 0,
    last = -100;
  function draw(now: number) {
    if (!gl || gl.isContextLost()) return;
    if (now - last > 42) {
      gl.uniform1f(time, now * 0.00032);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      last = now;
    }
    frame = requestAnimationFrame(draw);
  }
  function active(on: boolean) {
    cancelAnimationFrame(frame);
    if (on) frame = requestAnimationFrame(draw);
  }
  return {
    active,
    move: (x: number, y: number) => gl.uniform2f(pointer, x, 1 - y),
    dispose: () => {
      active(false);
      gl.deleteBuffer(buffer);
      gl.deleteProgram(program);
    },
  };
}
