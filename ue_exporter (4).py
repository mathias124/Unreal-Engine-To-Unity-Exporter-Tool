"""
UE to Unity HDRP Exporter
Unreal Engine 5.4 - Python Script

HOW TO USE:
  1. Select one or more Static Mesh actors in the Viewport
  2. Open the Output Log: Window > Output Log
  3. Run this script: Tools > Execute Python Script > select this file
  4. Find your export folder at EXPORT_DIR below

REQUIREMENTS:
  - Unreal Engine 5.4
  - Python plugin enabled (Edit > Plugins > Python Editor Script Plugin)
"""

import unreal
import os
import json
import shutil

# ─────────────────────────────────────────────
#  CONFIGURE THIS — where exports land on disk
# ─────────────────────────────────────────────
EXPORT_DIR = r"C:\Users\mfs20\Documents\UnrealToUnityExportHM"

# ─────────────────────────────────────────────
#  Texture parameter name aliases
#  Maps Unreal param names → HDRP slot keys
#  Add your own project's names here if needed
# ─────────────────────────────────────────────
TEXTURE_SLOT_MAP = {
    # BaseColor
    "basecolor":            "BaseColor",
    "base color":           "BaseColor",
    "diffuse":              "BaseColor",
    "albedo":               "BaseColor",
    "color":                "BaseColor",
    "colour":               "BaseColor",
    "base_color":           "BaseColor",

    # Normal
    "normal":               "Normal",
    "normalmap":            "Normal",
    "normal map":           "Normal",
    "normal_map":           "Normal",

    # ORM (Occlusion Roughness Metallic packed)
    "orm":                  "ORM",
    "occlusionroughnessmetallic": "ORM",
    "roughnessmetallic":    "ORM",
    "ormtexture":           "ORM",
    "packed":               "ORM",

    # Emissive
    "emissive":             "Emissive",
    "emissivecolor":        "Emissive",
    "emissive color":       "Emissive",
    "emissive_color":       "Emissive",

    # Opacity / Mask
    "opacity":              "Opacity",
    "opacitymask":          "Opacity",
    "opacity mask":         "Opacity",
    "mask":                 "Opacity",
}


# ─────────────────────────────────────────────
#  Helpers
# ─────────────────────────────────────────────

def resolve_slot(param_name: str) -> str:
    """Map a raw Unreal texture parameter name to an HDRP slot key."""
    return TEXTURE_SLOT_MAP.get(param_name.lower().strip(), param_name)


def export_asset(asset, destination_path: str) -> bool:
    """Export any UAsset to disk using Unreal's built-in exporter."""
    task = unreal.AssetExportTask()
    task.set_editor_property("object", asset)
    task.set_editor_property("filename", destination_path)
    task.set_editor_property("automated", True)
    task.set_editor_property("replace_identical", True)
    task.set_editor_property("prompt", False)
    success = unreal.Exporter.run_asset_export_task(task)
    return success


def get_texture_params(material) -> dict:
    """
    Read texture parameter values from a MaterialInstance or Material.
    Uses MaterialEditingLibrary which walks the full parent chain —
    so textures defined on a parent material are included even if the
    instance itself does not override them (common with pipe/sign materials).
    Returns { param_name: texture_asset, ... }
    """
    slots = {}

    if material is None:
        return slots

    try:
        # get_texture_parameter_names + get_texture_parameter_value traverse
        # the entire parent chain automatically. This is the key fix — the old
        # approach only read instance-level overrides.
        param_names = unreal.MaterialEditingLibrary.get_texture_parameter_names(material)
        for param_info in param_names:
            param_name = str(param_info.name)
            success, texture = unreal.MaterialEditingLibrary.get_texture_parameter_value(
                material, param_name
            )
            if success and texture is not None:
                slots[param_name] = texture

        if slots:
            return slots

    except Exception as e:
        unreal.log_warning(f"[UE2Unity] MaterialEditingLibrary failed for '{material.get_name()}': {e}")

    # Fallback: read instance-level overrides directly
    mat_instance = unreal.MaterialInstance.cast(material)
    if mat_instance:
        tex_params = mat_instance.get_editor_property("texture_parameter_values")
        for tp in tex_params:
            param_name = str(tp.get_editor_property("parameter_info").get_editor_property("name"))
            texture    = tp.get_editor_property("parameter_value")
            if texture is not None:
                slots[param_name] = texture

    if not slots:
        unreal.log_warning(f"[UE2Unity] No texture params found for '{material.get_name()}' — "
                           f"material may use hardcoded textures in the graph.")
    return slots


def safe_mkdir(path: str):
    os.makedirs(path, exist_ok=True)


# ─────────────────────────────────────────────
#  Main export logic
# ─────────────────────────────────────────────

def export_selected_actors():
    unreal.log("[UE2Unity] ── Starting export ──────────────────────────")

    # ── Get selected actors ──────────────────
    try:
        # UE 5.4 preferred API
        subsystem = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
        selected  = subsystem.get_selected_level_actors()
    except Exception:
        # Fallback
        selected = unreal.EditorLevelLibrary.get_selected_level_actors()

    if not selected:
        unreal.log_warning("[UE2Unity] No actors selected. Select Static Mesh actors in the Viewport first.")
        return

    unreal.log(f"[UE2Unity] Found {len(selected)} selected actor(s)")

    # ── Prepare export folder ─────────────────
    safe_mkdir(EXPORT_DIR)
    meshes_dir   = os.path.join(EXPORT_DIR, "Meshes")
    textures_dir = os.path.join(EXPORT_DIR, "Textures")
    safe_mkdir(meshes_dir)
    safe_mkdir(textures_dir)

    manifest = {
        "export_version": "1.0",
        "engine_version": "5.4",
        "assets": []
    }

    exported_meshes   = {}   # asset_path → fbx filename (avoid duplicate exports)
    exported_textures = {}   # asset_path → png filename (avoid duplicate exports)

    # ── Process each actor ────────────────────
    for actor in selected:

        # Only care about Static Mesh actors
        smc = actor.get_component_by_class(unreal.StaticMeshComponent)
        if smc is None:
            unreal.log_warning(f"[UE2Unity] '{actor.get_name()}' has no StaticMeshComponent — skipping.")
            continue

        static_mesh = smc.get_editor_property("static_mesh")
        if static_mesh is None:
            unreal.log_warning(f"[UE2Unity] '{actor.get_name()}' has no mesh assigned — skipping.")
            continue

        mesh_asset_path = static_mesh.get_path_name()
        mesh_name       = static_mesh.get_name()

        # ── Export FBX (once per unique mesh) ──
        if mesh_asset_path not in exported_meshes:
            fbx_filename = f"{mesh_name}.fbx"
            fbx_path     = os.path.join(meshes_dir, fbx_filename)
            ok = export_asset(static_mesh, fbx_path)
            if ok:
                unreal.log(f"[UE2Unity]   Exported mesh: {fbx_filename}")
                exported_meshes[mesh_asset_path] = fbx_filename
            else:
                unreal.log_error(f"[UE2Unity]   FAILED to export mesh: {mesh_name}")
                exported_meshes[mesh_asset_path] = None

        fbx_file = exported_meshes[mesh_asset_path]

        # ── Process material slots ─────────────
        num_slots    = smc.get_num_materials()
        slot_entries = []

        for slot_idx in range(num_slots):
            material  = smc.get_material(slot_idx)
            mat_name  = material.get_name() if material else "None"

            unreal.log(f"[UE2Unity]   Slot {slot_idx}: {mat_name}")

            # Read texture params from the material
            tex_params = get_texture_params(material)

            # Export each texture (once per unique texture)
            texture_files = []
            for slot_key, tex_asset in tex_params.items():
                tex_asset_path = tex_asset.get_path_name()

                if tex_asset_path not in exported_textures:
                    tex_name     = tex_asset.get_name()
                    png_filename = f"{tex_name}.png"
                    png_path     = os.path.join(textures_dir, png_filename)
                    ok = export_asset(tex_asset, png_path)
                    if ok:
                        unreal.log(f"[UE2Unity]     Exported texture [{slot_key}]: {png_filename}")
                        exported_textures[tex_asset_path] = png_filename
                    else:
                        unreal.log_error(f"[UE2Unity]     FAILED to export texture: {tex_name}")
                        exported_textures[tex_asset_path] = None

                exported_file = exported_textures.get(tex_asset_path)
                if exported_file:
                    # Array of {param, file} objects - required for Unity JsonUtility (no dict support)
                    texture_files.append({"param": slot_key, "file": exported_file})

            slot_entries.append({
                "slot_index":    slot_idx,
                "material_name": mat_name,
                "textures":      texture_files
            })

        # ── Build actor entry ──────────────────
        manifest["assets"].append({
            "actor_name":      actor.get_name(),
            "mesh_name":       mesh_name,
            "fbx_file":        fbx_file,
            "material_slots":  slot_entries
        })

    # ── Write manifest JSON ────────────────────
    manifest_path = os.path.join(EXPORT_DIR, "manifest.json")
    with open(manifest_path, "w") as f:
        json.dump(manifest, f, indent=2)

    unreal.log(f"[UE2Unity] ── Export complete ─────────────────────────")
    unreal.log(f"[UE2Unity] Output folder : {EXPORT_DIR}")
    unreal.log(f"[UE2Unity] Manifest      : {manifest_path}")
    unreal.log(f"[UE2Unity] Meshes        : {len(exported_meshes)}")
    unreal.log(f"[UE2Unity] Textures      : {len(exported_textures)}")
    unreal.log(f"[UE2Unity] ────────────────────────────────────────────")


# ── Entry point ───────────────────────────────
export_selected_actors()
