"""Scene around the car: straight two-lane road, grass, roadside clutter, sky, sun, camera."""

from __future__ import annotations

import math
import random

import bpy
from mathutils import Vector

from car import material


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def _plane(name, x0, x1, y0, y1, z, mat):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)], [], [(0, 1, 2, 3)])
    obj = bpy.data.objects.new(name, mesh)
    mesh.materials.append(mat)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def build_road(lane_width=3.6, shoulder=1.5, y0=-40.0, y1=400.0):
    grass = material("grass", (0.09, 0.16, 0.05), roughness=0.95)
    asphalt = material("asphalt", (0.05, 0.05, 0.055), roughness=0.85)
    white = material("line_white", (0.75, 0.75, 0.72), roughness=0.6)
    yellow = material("line_yellow", (0.75, 0.55, 0.05), roughness=0.6)
    half = lane_width + shoulder
    _plane("grass", -600, 600, -200, 900, 0.0, grass)
    _plane("road", -half, half, y0, y1, 0.004, asphalt)
    for x in (-lane_width, lane_width):
        _plane("edge_line", x - 0.06, x + 0.06, y0, y1, 0.008, white)
    y = y0
    while y < y1:  # dashed centre line: 3 m dash, 9 m gap
        _plane("centre_dash", -0.06, 0.06, y, y + 3.0, 0.008, yellow)
        y += 12.0


def build_clutter(seed=7, lane_width=3.6, shoulder=1.5):
    """Trees, poles and a few buildings so the detector sees a plausible street."""
    rng = random.Random(seed)
    bark = material("bark", (0.10, 0.06, 0.03), roughness=0.9)
    leaf = material("leaf", (0.05, 0.14, 0.04), roughness=0.9)
    wall = material("wall", (0.45, 0.40, 0.34), roughness=0.8)
    pole_mat = material("pole", (0.25, 0.22, 0.2), roughness=0.7)
    edge = lane_width + shoulder
    for side in (-1, 1):
        y = 18.0
        while y < 380:
            x = side * (edge + rng.uniform(5.0, 14.0))
            h = rng.uniform(5.0, 9.0)
            bpy.ops.mesh.primitive_cylinder_add(vertices=10, radius=0.22, depth=h * 0.45,
                                                location=(x, y, h * 0.225))
            bpy.context.object.data.materials.append(bark)
            bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=h * 0.33,
                                                  location=(x, y, h * 0.68))
            crown = bpy.context.object
            crown.scale = (1.0, 1.0, 1.25)
            crown.data.materials.append(leaf)
            y += rng.uniform(9.0, 22.0)
        for y in range(30, 380, 45):  # utility poles
            bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.12, depth=8.0,
                                                location=(side * (edge + 2.5), y, 4.0))
            bpy.context.object.data.materials.append(pole_mat)
    for _ in range(8):
        side = rng.choice((-1, 1))
        w, d, h = rng.uniform(8, 16), rng.uniform(8, 14), rng.uniform(3.5, 8)
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(side * (edge + rng.uniform(20, 40)),
                                                            rng.uniform(60, 360), h / 2))
        box = bpy.context.object
        box.scale = (w, d, h)
        box.data.materials.append(wall)


def build_sky(sun_elevation_deg=42.0, sun_azimuth_deg=215.0):
    """Sky dome plus a sun lamp. Azimuth is clockwise from +Y (the road direction)."""
    scene = bpy.context.scene
    world = bpy.data.worlds.new("sky")
    world.use_nodes = True
    scene.world = world
    nodes, links = world.node_tree.nodes, world.node_tree.links
    background = next(n for n in nodes if n.type == "BACKGROUND")
    sky = nodes.new("ShaderNodeTexSky")
    sky.sky_type = "HOSEK_WILKIE"
    el, az = math.radians(sun_elevation_deg), math.radians(sun_azimuth_deg)
    to_sun = Vector((math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), math.sin(el)))
    sky.sun_direction = to_sun
    sky.turbidity = 3.0
    links.new(sky.outputs[0], background.inputs["Color"])
    background.inputs["Strength"].default_value = 1.0

    light = bpy.data.lights.new("sun", "SUN")
    light.energy = 4.0
    light.angle = math.radians(0.53)
    sun = bpy.data.objects.new("sun", light)
    scene.collection.objects.link(sun)
    sun.rotation_euler = (-to_sun).to_track_quat("-Z", "Y").to_euler()


def build_camera(cfg):
    """Pinhole camera with the phone's focal length in pixels."""
    scene = bpy.context.scene
    data = bpy.data.cameras.new("phone")
    data.sensor_fit = "HORIZONTAL"
    data.sensor_width = 36.0
    data.lens = cfg["f_px"] * data.sensor_width / cfg["width"]
    data.clip_start, data.clip_end = 0.1, 2000.0
    cam = bpy.data.objects.new("phone", data)
    scene.collection.objects.link(cam)
    cam.location = cfg["position"]
    aim = Vector(cfg["look_at"]) - Vector(cfg["position"])
    cam.rotation_euler = aim.to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam
    scene.render.resolution_x, scene.render.resolution_y = cfg["width"], cfg["height"]
    scene.render.resolution_percentage = 100
    scene.render.fps = cfg["fps"]
    return cam


def setup_render(samples=16):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.eevee.taa_render_samples = samples
    scene.eevee.use_raytracing = True
    scene.render.use_motion_blur = False  # S0 is clean; shutter blur arrives in S1
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.compression = 15
