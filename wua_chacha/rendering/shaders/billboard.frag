#version 330
uniform sampler2D sprite;
in vec2 uv;
out vec4 frag;

void main() {
    vec4 pixel = texture(sprite, uv);
    if (pixel.a < 0.5) discard;
    frag = vec4(pixel.rgb, 1.0);
}
