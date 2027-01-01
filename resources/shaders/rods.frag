#version 330 core
in vec3 v_normal;
in vec3 v_color;
// Towards the eye and towards the light, which comes over its shoulder.
uniform vec3 u_eye;
uniform vec3 u_light;
out vec4 fragColor;

void main() {
    vec3 n = normalize(v_normal);
    if (dot(n, u_eye) < 0.0) n = -n;
    float shine = pow(max(dot(n, normalize(u_eye + u_light)), 0.0), 40.0);
    vec3 c = v_color * (0.42 + 0.68 * max(dot(n, u_light), 0.0)) + 0.28 * shine;
    fragColor = vec4(c, 1.0);
}
