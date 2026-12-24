"""Writes the Godot shader from stack.glsl, so that the game and the review page can never drift apart."""
from pathlib import Path
D = Path(__file__).parent
HEAD = '''// Written by make_shader.py from stack.glsl. Do not edit here.
// One flat panel that looks like a box with three painted boards inside. No hole in the building is needed.
shader_type spatial;
render_mode cull_back, unshaded;
uniform sampler2D back_tex : source_color, filter_linear_mipmap_anisotropic;
uniform sampler2D mid_tex : source_color, filter_linear_mipmap_anisotropic;
uniform sampler2D front_tex : source_color, filter_linear_mipmap_anisotropic;
uniform sampler2D street_tex : source_color, filter_linear_mipmap, repeat_disable;
uniform vec2 win = vec2(4.5, 2.52);
uniform vec3 depth = vec3(0.06, 0.36, 0.72);
uniform vec3 sway = vec3(0.0);
uniform vec3 side_col : source_color = vec3(0.7, 0.5, 0.3);
uniform vec3 glass = vec3(0.0, 0.0, 1.0);   // how much of the real effect, an even amount on top, brightness of the reflection
uniform float energy = 1.0;
varying float now;
varying vec2 street_pos;
'''
def godot():
    body = (D/'stack.glsl').read_text()
    # Godot only allows the clock in vertex() and fragment(), so the shared code takes it as a parameter
    body = body.replace('float d, float move) {','float d, float move, float now) {').replace(', sway.z)',', sway.z, now)').replace(', sway.y)',', sway.y, now)').replace(', sway.x)',', sway.x, now)').replace('window_color(vec2 p, vec3 dir)','window_color(vec2 p, vec3 dir, float now)')
    return HEAD.replace('varying float now;\n','') + body + '''
void vertex() { street_pos = vec2((MODEL_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).z, 0.0); }
void fragment() {
	vec3 v = -VIEW;
	vec3 dir = vec3(dot(v, TANGENT), -dot(v, BINORMAL), max(dot(v, -NORMAL), 0.06));
	vec2 p = UV * win;
	ALBEDO = glass_over(window_color(p, dir, TIME) * energy, p, dir, street_pos);
}
'''
if __name__ == '__main__': (D/'window_stack.gdshader').write_text(godot())
