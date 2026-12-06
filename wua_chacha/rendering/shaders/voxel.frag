#version 330
uniform vec3 eye;
uniform bool use_fog;
in vec3 surface_normal;
in vec3 surface_color;
in vec2 uv;
in vec3 world_position;
out vec4 frag;

void main() {
    vec3 light = normalize(vec3(-0.45, -0.65, 1.35));
    float shade = 0.48 + 0.60 * max(0.0, dot(light, surface_normal));
    vec2 border = min(uv, 1.0 - uv);
    float bevel = mix(0.70, 1.0, smoothstep(0.015, 0.055, min(border.x, border.y)));
    vec3 lit = surface_color * shade * bevel;
    if (use_fog) {
        float fog = smoothstep(4.0, 18.0, distance(eye, world_position)) * 0.82;
        lit = mix(lit, vec3(0.05, 0.08, 0.13), fog);
    }
    frag = vec4(lit, 1.0);
}
