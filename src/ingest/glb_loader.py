from __future__ import annotations
import io
import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import numpy as np
import pygltflib
from PIL import Image


@dataclass
class MeshData:
    verts: np.ndarray          # (N, 3) float32, in mm.  X=width, Y=height, Z=length (heel→toe)
    faces: np.ndarray          # (M, 3) uint32, CCW winding (outward normals)
    uvs: np.ndarray            # (N, 2) float32, or zeros
    textures: dict[str, Image.Image]  # "diffuse", "normal", "orm"
    roughness: float
    metallic: float
    node_names: list[str]
    source_file: str
    scale_mm_per_unit: float


def load_glb(glb_path: Path, reference_length_mm: float = 280.0) -> MeshData:
    """
    Load a GLB file and return a MeshData with vertices scaled to mm.

    Axis convention (glTF Y-up, no permutation applied):
        X = width  (left / right)
        Y = height (bottom / top)
        Z = length (heel → toe, or toe → heel depending on model)

    The longest raw axis is assumed to be the shoe length and is scaled to
    reference_length_mm.  No axis reordering is done — glTF models are already
    in a sensible Y-up orientation and permuting axes reverses face winding.
    """
    glb = pygltflib.GLTF2().load(str(glb_path))
    blob = glb.binary_blob()

    def _read_accessor(acc_idx: int) -> np.ndarray:
        acc = glb.accessors[acc_idx]
        bv = glb.bufferViews[acc.bufferView]
        offset = bv.byteOffset + (acc.byteOffset or 0)
        type_map = {
            "SCALAR": (1, np.float32),
            "VEC2":   (2, np.float32),
            "VEC3":   (3, np.float32),
            "VEC4":   (4, np.float32),
        }
        components, dtype = type_map.get(acc.type, (1, np.float32))
        if acc.componentType == 5125:   # UNSIGNED_INT
            dtype = np.uint32
        elif acc.componentType == 5123: # UNSIGNED_SHORT
            dtype = np.uint16
        n_bytes = acc.count * components * np.dtype(dtype).itemsize
        raw = blob[offset: offset + n_bytes]
        arr = np.frombuffer(raw, dtype=dtype)
        return arr.reshape(-1, components) if components > 1 else arr

    # ── Collect geometry ──────────────────────────────────────────────────────
    verts = faces = uvs = None
    for mesh in glb.meshes:
        for prim in mesh.primitives:
            pos_idx = getattr(prim.attributes, "POSITION", None)
            uv_idx  = getattr(prim.attributes, "TEXCOORD_0", None)
            if pos_idx is None:
                continue
            verts = _read_accessor(pos_idx).astype(np.float32)
            if prim.indices is not None:
                faces = _read_accessor(prim.indices).reshape(-1, 3).astype(np.uint32)
            else:
                # Non-indexed geometry: sequential triangles
                n_verts = len(verts)
                faces = np.arange((n_verts // 3) * 3, dtype=np.uint32).reshape(-1, 3)
            uvs = (
                _read_accessor(uv_idx).astype(np.float32)
                if uv_idx is not None
                else np.zeros((len(verts), 2), dtype=np.float32)
            )
            break
        if verts is not None:
            break

    if verts is None:
        raise ValueError(f"No mesh with POSITION accessor found in {glb_path}")

    # ── Scale to mm ───────────────────────────────────────────────────────────
    # glTF is Y-up.  For sneakers the longest raw axis is typically Z (length).
    # We do NOT permute axes — that reverses winding and corrupts normals.
    extents = verts.max(axis=0) - verts.min(axis=0)
    longest = float(extents.max())
    scale = reference_length_mm / longest if longest > 0 else 1.0
    verts_mm = (verts * scale).astype(np.float32)

    # Centre the shoe at origin (helps renderer framing)
    centre = (verts_mm.min(axis=0) + verts_mm.max(axis=0)) * 0.5
    verts_mm -= centre

    # ── Axis orientation correction ───────────────────────────────────────────
    # Some exporters (e.g. Blender Z-up → glTF) produce shoes with inverted Y
    # (outsole faces have normals pointing +Y instead of -Y in glTF Y-up space).
    # Detect this by checking whether the bottom faces' normals mostly point UP.
    v0_raw = verts_mm[faces[:, 0]]
    v1_raw = verts_mm[faces[:, 1]]
    v2_raw = verts_mm[faces[:, 2]]
    nrm    = np.cross(v1_raw - v0_raw, v2_raw - v0_raw)
    mag    = np.linalg.norm(nrm, axis=1, keepdims=True)
    mag    = np.where(mag < 1e-9, 1.0, mag)
    nrm   /= mag
    # "Bottom" faces = centroids in lower 15% of Y
    cz = (v0_raw + v1_raw + v2_raw) / 3.0
    y_min, y_max = verts_mm[:, 1].min(), verts_mm[:, 1].max()
    bot_thresh = y_min + 0.15 * (y_max - y_min)
    bot_mask   = cz[:, 1] < bot_thresh
    if bot_mask.sum() > 0:
        avg_ny_bottom = float(nrm[bot_mask, 1].mean())
    else:
        avg_ny_bottom = 0.0
    # If bottom faces' normals point mostly upward (avg_ny > 0), Y is flipped
    if avg_ny_bottom > 0.05:
        verts_mm[:, 1] = -verts_mm[:, 1]
        # Flipping one axis reverses winding → swap v1↔v2 to keep normals outward
        faces = faces[:, [0, 2, 1]]

    # ── Textures ──────────────────────────────────────────────────────────────
    diffuse_img_idx = None
    normal_img_idx = None
    orm_img_idx = None

    if glb.materials:
        mat = glb.materials[0]

        # 1. Resolve Diffuse/BaseColor
        diffuse_tex_idx = None
        if mat.extensions and "KHR_materials_pbrSpecularGlossiness" in mat.extensions:
            spec_gloss = mat.extensions["KHR_materials_pbrSpecularGlossiness"]
            if "diffuseTexture" in spec_gloss:
                diffuse_tex_idx = spec_gloss["diffuseTexture"].get("index")

        if diffuse_tex_idx is None and mat.pbrMetallicRoughness:
            pbr = mat.pbrMetallicRoughness
            if pbr.baseColorTexture:
                diffuse_tex_idx = pbr.baseColorTexture.index

        if diffuse_tex_idx is not None and diffuse_tex_idx < len(glb.textures):
            diffuse_img_idx = glb.textures[diffuse_tex_idx].source

        # 2. Resolve Normal Map
        if mat.normalTexture:
            normal_tex_idx = mat.normalTexture.index
            if normal_tex_idx is not None and normal_tex_idx < len(glb.textures):
                normal_img_idx = glb.textures[normal_tex_idx].source

        # 3. Resolve ORM Map
        orm_tex_idx = None
        if mat.occlusionTexture:
            orm_tex_idx = mat.occlusionTexture.index
        elif mat.pbrMetallicRoughness and mat.pbrMetallicRoughness.metallicRoughnessTexture:
            orm_tex_idx = mat.pbrMetallicRoughness.metallicRoughnessTexture.index
        elif mat.extensions and "KHR_materials_pbrSpecularGlossiness" in mat.extensions:
            spec_gloss = mat.extensions["KHR_materials_pbrSpecularGlossiness"]
            if "specularGlossinessTexture" in spec_gloss:
                orm_tex_idx = spec_gloss["specularGlossinessTexture"].get("index")

        if orm_tex_idx is not None and orm_tex_idx < len(glb.textures):
            orm_img_idx = glb.textures[orm_tex_idx].source

    # Fallback to positional loading if not resolved
    if diffuse_img_idx is None:
        diffuse_img_idx = 0 if len(glb.images) > 0 else None
    if normal_img_idx is None:
        normal_img_idx = 1 if len(glb.images) > 1 else None
    if orm_img_idx is None:
        orm_img_idx = 2 if len(glb.images) > 2 else None

    textures: dict[str, Image.Image] = {}
    resolved_indices = {
        "diffuse": diffuse_img_idx,
        "normal": normal_img_idx,
        "orm": orm_img_idx,
    }

    for name, img_idx in resolved_indices.items():
        if img_idx is not None and img_idx < len(glb.images):
            img_def = glb.images[img_idx]
            if img_def.bufferView is None:
                continue
            bv = glb.bufferViews[img_def.bufferView]
            raw = blob[bv.byteOffset : bv.byteOffset + bv.byteLength]
            try:
                img = Image.open(io.BytesIO(raw)).convert("RGB")
                textures[name] = img
            except Exception:
                continue

    # ── PBR material ─────────────────────────────────────────────────────────
    roughness = metallic = 0.5
    if glb.materials:
        mat = glb.materials[0]
        pbr = mat.pbrMetallicRoughness
        if pbr:
            roughness = pbr.roughnessFactor if pbr.roughnessFactor is not None else 0.5
            metallic  = pbr.metallicFactor  if pbr.metallicFactor  is not None else 0.0
            
        # Parse KHR_materials_pbrSpecularGlossiness extension if present
        if mat.extensions and "KHR_materials_pbrSpecularGlossiness" in mat.extensions:
            spec_gloss = mat.extensions["KHR_materials_pbrSpecularGlossiness"]
            if "glossinessFactor" in spec_gloss:
                roughness = 1.0 - float(spec_gloss["glossinessFactor"])
            if "specularFactor" in spec_gloss:
                specular = spec_gloss["specularFactor"]
                # Specular factor is [R, G, B]. If average is high, it's reflective.
                metallic = float(np.mean(specular)) if isinstance(specular, list) else 0.0

    node_names = (
        [n.name or f"node_{i}" for i, n in enumerate(glb.nodes)]
        if glb.nodes else []
    )

    return MeshData(
        verts=verts_mm,
        faces=faces,
        uvs=uvs,
        textures=textures,
        roughness=roughness,
        metallic=metallic,
        node_names=node_names,
        source_file=glb_path.name,
        scale_mm_per_unit=scale,
    )
