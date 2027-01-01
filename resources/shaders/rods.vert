#version 330 core
// The bars of the reinforcement (core/bar_rods.py): a strip round each
// straight part, made here from the number of the vertex alone.
layout(location = 0) in vec3 a_from;
layout(location = 1) in vec3 a_to;
layout(location = 2) in vec2 a_thick;
layout(location = 3) in vec3 a_color;
uniform mat4 u_mvp;
uniform vec4 u_clip_planes[7];
uniform int u_clip_count;
out float gl_ClipDistance[8];
out vec3 v_normal;
out vec3 v_color;
const int SIDES = 8;

void main() {
    vec3 way = normalize(a_to - a_from);
    vec3 u = normalize(cross(way, abs(way.z) < 0.9 ? vec3(0, 0, 1)
                                                   : vec3(1, 0, 0)));
    vec3 v = cross(way, u);
    float a = 6.2831853 * float(gl_VertexID / 2) / float(SIDES);
    vec3 n = cos(a) * u + sin(a) * v;
    bool far = gl_VertexID % 2 == 1;
    vec3 at = far ? a_to + n * a_thick.y : a_from + n * a_thick.x;
    v_normal = a_thick.y < a_thick.x ? way : n;
    v_color = a_color;
    for (int i = 0; i < 7; ++i)
        gl_ClipDistance[i] = i < u_clip_count
            ? dot(u_clip_planes[i].xyz, at) + u_clip_planes[i].w : 1.0;
    gl_ClipDistance[7] = 1.0;
    gl_Position = u_mvp * vec4(at, 1.0);
}
