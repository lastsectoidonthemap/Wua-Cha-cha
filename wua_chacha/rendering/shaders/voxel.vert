#version 330
uniform mat4 transform;
in vec3 position;
in vec3 normal;
in vec3 color;
in vec2 tile_uv;
out vec3 surface_normal;
out vec3 surface_color;
out vec2 uv;
out vec3 world_position;

void main() {
    gl_Position = transform * vec4(position, 1.0);
    surface_normal = normal;
    surface_color = color;
    uv = tile_uv;
    world_position = position;
}
