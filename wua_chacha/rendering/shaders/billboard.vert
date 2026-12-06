#version 330
uniform mat4 transform;
uniform vec3 center;
uniform vec3 camera_right;
uniform vec3 camera_up;
in vec2 corner;
out vec2 uv;

void main() {
    vec3 world = center + corner.x * camera_right + corner.y * camera_up;
    gl_Position = transform * vec4(world, 1.0);
    uv = corner / 0.88 + 0.5;
}
