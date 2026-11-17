shader_type spatial;
render_mode cull_disabled;
uniform sampler2D atlas : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform int surface_kind = 0;
uniform float night : hint_range(0.0,1.0) = 0.0;
uniform bool painterly = false;
void fragment(){
 vec2 uv=UV;
 if(surface_kind==0){uv=vec2(fract(UV.x), .5+fract(UV.y)*.5);}
 vec3 tex=texture(atlas,uv).rgb;
 ALBEDO=COLOR.rgb*(surface_kind==1?vec3(1.0):tex);
 ROUGHNESS=.87;
 float window=surface_kind==0?step(tex.r,tex.b-.025):0.0;
 float variation=step(.48,fract(sin(dot(floor(UV),vec2(12.9898,78.233)))*43758.5453));
 EMISSION=night*(window*variation*vec3(1.0,.65,.25)*.65+(surface_kind==2?tex*.9:vec3(0.0)));
}
void light(){
 float n=dot(NORMAL,LIGHT);
 float shade=painterly?mix(.3,1.0,smoothstep(-.2,.7,n)):(n>.55?1.0:(n>0.0?.72:.48));
 DIFFUSE_LIGHT+=ALBEDO*LIGHT_COLOR*ATTENUATION*shade/3.14159265;
}
