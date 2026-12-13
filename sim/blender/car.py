"""A procedural car with true outside dimensions (default: Tesla Model Y).

No downloaded assets, so nothing to license. Local axes: +Y forward, +X right,
+Z up, origin on the ground under the middle of the car.
"""

from __future__ import annotations

import math

import bmesh
import bpy

LENGTH = 4.751  # bumper to bumper
BODY_WIDTH = 1.921  # without mirrors
HEIGHT = 1.624
WHEELBASE = 2.890
WHEEL_RADIUS = 0.36
WHEEL_WIDTH = 0.255


def material(name, color, metallic=0.0, roughness=0.5, emission=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if emission:
        bsdf.inputs["Emission Color"].default_value = (*color, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission
    return mat


def _extrude_profile(name, profile, half_width, mats, edge_mats=None, bevel=0.0):
    """Extrude a side profile [(y, z), ...] across the car.

    `half_width(y, z)` gives the half-width at each profile point, which lets the
    nose and tail taper in plan view and the cabin lean inward.
    """
    bm = bmesh.new()
    left = [bm.verts.new((-half_width(y, z), y, z)) for y, z in profile]
    right = [bm.verts.new((half_width(y, z), y, z)) for y, z in profile]
    n = len(profile)
    for i in range(n):
        j = (i + 1) % n
        face = bm.faces.new((left[i], left[j], right[j], right[i]))
        face.material_index = (edge_mats or {}).get(i, 0)
    bm.faces.new(left[::-1])
    bm.faces.new(right)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    for mat in mats:
        mesh.materials.append(mat)
    bpy.context.scene.collection.objects.link(obj)
    if bevel:
        mod = obj.modifiers.new("bevel", "BEVEL")
        mod.width = bevel
        mod.segments = 3
        mod.limit_method = "ANGLE"
        mod.angle_limit = math.radians(25)
    for poly in mesh.polygons:
        poly.use_smooth = False
    return obj


def _box(name, size, location, mat):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=location)
    obj = bpy.context.object
    obj.name = name
    obj.scale = size
    obj.data.materials.append(mat)
    return obj


def _wheel(name, location, tire, hub):
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=48, radius=WHEEL_RADIUS, depth=WHEEL_WIDTH, location=location,
        rotation=(0.0, math.radians(90), 0.0),
    )
    wheel = bpy.context.object
    wheel.name = name
    wheel.data.materials.append(tire)
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=32, radius=WHEEL_RADIUS * 0.62, depth=WHEEL_WIDTH + 0.01, location=location,
        rotation=(0.0, math.radians(90), 0.0),
    )
    rim = bpy.context.object
    rim.name = name + "_rim"
    rim.data.materials.append(hub)
    return [wheel, rim]


def build_car(color=(0.55, 0.06, 0.05)):
    """Build the car; return (root empty, list of mesh objects)."""
    paint = material("paint", color, metallic=0.35, roughness=0.3)
    glass = material("glass", (0.02, 0.025, 0.03), metallic=0.0, roughness=0.08)
    tire = material("tire", (0.015, 0.015, 0.015), roughness=0.9)
    hub = material("hub", (0.6, 0.6, 0.62), metallic=0.9, roughness=0.35)
    trim = material("trim", (0.03, 0.03, 0.03), roughness=0.6)
    head = material("headlight", (1.0, 0.97, 0.9), roughness=0.2, emission=1.5)
    tail = material("taillight", (0.7, 0.02, 0.02), roughness=0.3, emission=0.6)
    plate = material("plate", (0.9, 0.9, 0.88), roughness=0.5)

    half_l, half_w = LENGTH / 2, BODY_WIDTH / 2

    def body_half_width(y, z):
        # Full width between the axles, tapering to 82 % at the bumpers.
        taper = max(0.0, (abs(y) - 1.9) / (half_l - 1.9))
        sill = 0.96 if z < 0.3 else 1.0
        return half_w * (1.0 - 0.18 * min(1.0, taper) ** 1.5) * sill

    body_profile = [
        (-2.28, 0.20), (-half_l, 0.48), (-2.36, 0.90), (-2.24, 1.02),
        (1.06, 1.00), (1.95, 0.88), (2.32, 0.70), (half_l, 0.45), (2.26, 0.20),
    ]
    body = _extrude_profile("body", body_profile, body_half_width, [paint, trim],
                            edge_mats={8: 1}, bevel=0.05)

    def cabin_half_width(y, z):
        lean = min(1.0, max(0.0, (z - 1.0) / 0.5))
        return half_w * (0.95 - 0.17 * lean)

    cabin_profile = [(-2.20, 1.0), (-1.60, 1.48), (-0.60, HEIGHT), (0.15, 1.585), (1.06, 1.0)]
    # Edges 1 and 2 are the roof; the rest is glass.
    cabin = _extrude_profile("cabin", cabin_profile, cabin_half_width, [glass, paint],
                             edge_mats={1: 1, 2: 1}, bevel=0.03)

    parts = [body, cabin]
    wheel_x = half_w - WHEEL_WIDTH / 2 + 0.005
    for iy, y in enumerate((-WHEELBASE / 2, WHEELBASE / 2)):
        for ix, x in enumerate((-wheel_x, wheel_x)):
            parts += _wheel(f"wheel_{iy}{ix}", (x, y + 0.03, WHEEL_RADIUS), tire, hub)

    for sign in (-1, 1):
        parts.append(_box("mirror", (0.11, 0.07, 0.13), (sign * (half_w + 0.045), 0.95, 1.06), paint))
        parts.append(_box("headlight", (0.36, 0.03, 0.09), (sign * 0.55, 2.33, 0.72), head))
        parts.append(_box("taillight", (0.40, 0.03, 0.10), (sign * 0.55, -2.365, 0.93), tail))
    parts.append(_box("plate_rear", (0.305, 0.01, 0.152), (0.0, -half_l + 0.005, 0.62), plate))
    parts.append(_box("plate_front", (0.305, 0.01, 0.152), (0.0, half_l - 0.012, 0.44), plate))
    parts.append(_box("grille", (1.1, 0.01, 0.12), (0.0, 2.345, 0.33), trim))

    root = bpy.data.objects.new("car", None)
    bpy.context.scene.collection.objects.link(root)
    for obj in parts:
        obj.parent = root
    return root, parts
