shader_type sky;
render_mode use_debanding;

// Hong Kong sky for the PBR mode: scattering-style gradient, an HDR sun disk
// bright enough to bloom, drifting humid cumulus, moon and a thin star field
// washed out by city glow. Colours are driven from render_modes.gd by hour.

uniform vec3 zenith_color : source_color = vec3(0.24, 0.42, 0.72);
uniform vec3 horizon_color : source_color = vec3(0.78, 0.82, 0.86);
uniform vec3 ground_color : source_color = vec3(0.30, 0.31, 0.32);
uniform vec3 sun_tint : source_color = vec3(1.0, 0.95, 0.88);
uniform float sky_energy = 1.0;
uniform float sun_disk_energy = 60.0;
uniform float night = 0.0;
uniform float cloud_cover : hint_range(0.0, 1.0) = 0.45;
uniform vec3 city_glow : source_color = vec3(0.55, 0.30, 0.16);
uniform vec3 moon_dir = vec3(0.45, 0.75, 0.5);
uniform vec3 sun_dir = vec3(0.0, 1.0, 0.0); // toward the sun (the light node turns to the moon at night)

const float SUN_RADIUS = 0.0075;   // radians; ~1.7x the real sun so it reads on screen
const float MOON_RADIUS = 0.0065;

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float hash3(vec3 p) { return fract(sin(dot(p, vec3(127.1, 311.7, 74.7))) * 43758.5453); }

float noise(vec2 p) {
	vec2 i = floor(p); vec2 f = fract(p);
	vec2 u = f * f * (3.0 - 2.0 * f);
	return mix(mix(hash(i), hash(i + vec2(1, 0)), u.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), u.x), u.y);
}

float fbm(vec2 p) {
	float v = 0.0; float a = 0.5;
	mat2 r = mat2(vec2(0.8, 0.6), vec2(-0.6, 0.8));
	for (int i = 0; i < 6; i++) { v += a * noise(p); p = r * p * 2.03 + 11.7; a *= 0.5; }
	return v;
}

void sky() {
	vec3 dir = normalize(EYEDIR);
	float up = dir.y;
	vec3 sun = normalize(sun_dir);
	float sun_up = sun.y;
	float mu = dot(dir, sun);

	// Base gradient: zenith to a bright humid horizon band.
	float h = clamp(up, 0.0, 1.0);
	vec3 col = mix(horizon_color, zenith_color, pow(h, 0.42));
	// Forward scattering: the horizon warms and brightens toward the sun.
	float toward = pow(max(mu, 0.0), 3.0) * (1.0 - h) * (1.0 - night);
	col += sun_tint * toward * mix(0.25, 0.7, 1.0 - clamp(sun_up * 4.0, 0.0, 1.0));
	// Mie halo around the sun.
	float day = clamp(sun_up * 8.0 + 0.4, 0.0, 1.0);
	col += sun_tint * (pow(max(mu, 0.0), 600.0) * 6.0 + pow(max(mu, 0.0), 40.0) * 0.35) * day;
	// Below the horizon: a short fade to the ground colour (mostly hidden by sea and hills).
	col = mix(col, ground_color, smoothstep(0.0, -0.08, up));

	// Night: city glow reflected off the haze near the horizon, few stars.
	col += city_glow * night * 0.35 * pow(1.0 - h, 3.0);
	if (!AT_CUBEMAP_PASS && night > 0.0 && up > 0.0) {
		vec3 cell = floor(dir * 420.0);
		float s = hash3(cell);
		float star = step(0.9975, s) * smoothstep(0.1, 0.5, up);
		col += vec3(0.9, 0.92, 1.0) * star * night * 1.6 * (0.4 + 0.6 * hash3(cell + 3.1));
	}

	// Sun disk with limb darkening; HDR energy feeds the bloom.
	if (!AT_CUBEMAP_PASS) {
		float ang = acos(clamp(mu, -1.0, 1.0));
		float disk = 1.0 - smoothstep(SUN_RADIUS * 0.85, SUN_RADIUS, ang);
		float limb = sqrt(max(1.0 - pow(ang / SUN_RADIUS, 2.0), 0.0));
		col += sun_tint * disk * (0.45 + 0.55 * limb) * sun_disk_energy * smoothstep(-0.02, 0.02, sun_up);
		vec3 md = normalize(moon_dir);
		float mang = acos(clamp(dot(dir, md), -1.0, 1.0));
		float moon = 1.0 - smoothstep(MOON_RADIUS * 0.8, MOON_RADIUS, mang);
		float maria = 0.75 + 0.25 * fbm(dir.xz * 900.0);
		col += vec3(0.85, 0.88, 0.95) * moon * maria * 3.0 * night;
		col += vec3(0.5, 0.55, 0.7) * pow(max(dot(dir, md), 0.0), 900.0) * 0.6 * night;
	}

	// Clouds on a plane above the city; fade into the horizon haze.
	if (up > 0.01) {
		vec2 uv = dir.xz / (up + 0.12) * 1.6 + vec2(TIME * 0.004, TIME * 0.0015);
		float base = fbm(uv);
		float cover = mix(0.72, 0.38, cloud_cover);
		float dens = smoothstep(cover, cover + 0.22, base);
		// Self-shadow: sample toward the sun; thick parts darken.
		float toward_sun = fbm(uv + sun.xz * 0.06);
		float shade = clamp(1.0 - (toward_sun - base) * 3.0, 0.45, 1.2);
		vec3 lit = mix(vec3(0.95, 0.96, 0.98), sun_tint, 0.55) * (0.55 + 0.6 * day) * shade;
		vec3 under = mix(horizon_color * 0.85, zenith_color * 0.7, 0.4);
		vec3 cloud = mix(under, lit, smoothstep(0.0, 0.6, day) * 0.85 + 0.15);
		cloud += sun_tint * pow(max(mu, 0.0), 12.0) * 0.8 * day; // silver lining near the sun
		cloud = mix(cloud, city_glow * 0.55 + vec3(0.02, 0.02, 0.035), night); // underlit by the city at night
		float fade = smoothstep(0.01, 0.22, up);
		col = mix(col, cloud, dens * fade * 0.92);
	}

	COLOR = col * sky_energy;
}
