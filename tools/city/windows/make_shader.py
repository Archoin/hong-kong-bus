"""Writes the Godot shader from stack.glsl, so that the game and the review page can never drift apart."""
from pathlib import Path
D = Path(__file__).parent
HEAD = '''// Written by make_shader.py from stack.glsl. Do not edit here.
// One flat panel that looks like a box with three painted boards inside. No hole in the building is needed.
shader_type spatial;
render_mode cull_back, unshaded;
uniform sampler2D back_tex : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform sampler2D mid_tex : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform sampler2D front_tex : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform sampler2D street_tex : source_color, filter_linear_mipmap, repeat_disable;
uniform vec2 win = vec2(4.5, 2.52);
uniform vec4 part = vec4(0.0, 0.0, 1.0, 1.0);   // the part of the picture this pane shows: left, top, width, height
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
	vec2 p = (part.xy + UV * part.zw) * win;
	ALBEDO = glass_over(window_color(p, dir, TIME) * energy, p, dir, street_pos);
}
'''
GAME = '''// Written by tools/city/windows/make_shader.py from stack.glsl. Do not edit here.
// One flat panel that looks like a shop with three painted boards inside. scripts/shop_rooms.gd puts it over the flat picture of a window that is close to the camera.
// UV: place in the room, from its top left corner, 0 to 1. UV2: place of the flat picture on the sheet of the block.
shader_type spatial;
render_mode cull_back, unshaded, shadows_disabled;
uniform sampler2D back_tex : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform sampler2D mid_tex : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform sampler2D front_tex : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform sampler2D sheet : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform sampler2D street_day : source_color, filter_linear_mipmap, repeat_disable;
uniform sampler2D street_night : source_color, filter_linear_mipmap, repeat_disable;
uniform vec2 win = vec2(4.5, 2.52);
uniform vec3 depth = vec3(0.06, 0.36, 0.72);
uniform vec3 sway = vec3(0.0);
uniform vec3 side_col : source_color = vec3(0.7, 0.5, 0.3);
uniform float dim = 0.8;       // brightness at night: less for a mostly white room, or it would glow over its own drawing
uniform float night = 0.0;
uniform float ready = 1.0;     // 0: the flat picture, 1: the room
varying flat vec2 street_pos;
'''
def game():
    body = (D/'stack.glsl').read_text()
    body = body.replace('float d, float move) {','float d, float move, float now) {').replace(', sway.z)',', sway.z, now)').replace(', sway.y)',', sway.y, now)').replace(', sway.x)',', sway.x, now)').replace('window_color(vec2 p, vec3 dir)','window_color(vec2 p, vec3 dir, float now)')
    body = body.replace('glass_over(vec3 c, vec2 p, vec3 dir, vec2 along) {','glass_over(vec3 c, vec2 p, vec3 dir, vec2 along) {\n\tvec3 glass = mix(vec3(1.0, 0.018, 0.715), vec3(1.0, 0.02, 1.3), night);')
    a = body.index('	vec3 s = texture(street_tex, '); b = body.index(').rgb;', a); at = body[a+len('	vec3 s = texture(street_tex, '):b]
    body = body[:a]+f'	vec2 m = {at};\n	vec3 s = mix(texture(street_day, m).rgb, texture(street_night, m).rgb, night);'+body[b+len(').rgb;'):]
    return GAME + body + '''
void vertex() { street_pos = vec2(COLOR.r * 80.0, 0.0); }
void fragment() {
	// a shop window stands upright, so the room is squared up by the world's up and not by the texture
	vec3 up = normalize((VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz), n = normalize(NORMAL), v = -VIEW;
	vec3 dir = vec3(dot(v, normalize(cross(up, n))), -dot(v, up), max(dot(v, -n), 0.06));
	vec2 p = UV * win;
	float bright = mix(0.84, dim, night);
	vec3 far = texture(sheet, UV2).rgb;
	vec3 room = glass_over(window_color(p, dir, TIME) * bright, p, dir, street_pos);
	ALBEDO = mix(far * bright, room, ready);
}
'''
if __name__ == '__main__': (D/'window_stack.gdshader').write_text(godot()); (D.parents[2]/'assets/shaders/shop_room.gdshader').write_text(game())
