"""
UE to Unity Exporter — Selected Actors
Unreal Engine 5.4 - Python Script

HOW TO USE:
  1. Select one or more actors in the Viewport
  2. Tools > Execute Python Script > select this file
  3. Find your export at EXPORT_DIR below
"""

import unreal
import os
import json

EXPORT_DIR = r"C:\Users\mfs20\Documents\UnrealToUnityExportHM"

TEXTURE_SLOT_MAP = {
    "basecolor":                  "BaseColor",
    "base color":                 "BaseColor",
    "diffuse":                    "BaseColor",
    "albedo":                     "BaseColor",
    "color":                      "BaseColor",
    "colour":                     "BaseColor",
    "base_color":                 "BaseColor",
    "normal":                     "Normal",
    "normalmap":                  "Normal",
    "normal map":                 "Normal",
    "normal_map":                 "Normal",
    "orm":                        "ORM",
    "occlusionroughnessmetallic": "ORM",
    "roughnessmetallic":          "ORM",
    "ormtexture":                 "ORM",
    "packed":                     "ORM",
    "emissive":                   "Emissive",
    "emissivecolor":              "Emissive",
    "emissive color":             "Emissive",
    "emissive_color":             "Emissive",
    "opacity":                    "Opacity",
    "opacitymask":                "Opacity",
    "opacity mask":               "Opacity",
    "mask":                       "Opacity",
}


def safe_mkdir(path):
    os.makedirs(path, exist_ok=True)


def export_asset(asset, destination_path):
    task = unreal.AssetExportTask()
    task.set_editor_property("object", asset)
    task.set_editor_property("filename", destination_path)
    task.set_editor_property("automated", True)
    task.set_editor_property("replace_identical", True)
    task.set_editor_property("prompt", False)
    unreal.Exporter.run_asset_export_task(task)
    return os.path.exists(destination_path)


def export_animation_sequence(anim_seq, destination_path):
    task = unreal.AssetExportTask()
    task.set_editor_property("object", anim_seq)
    task.set_editor_property("filename", destination_path)
    task.set_editor_property("automated", True)
    task.set_editor_property("replace_identical", True)
    task.set_editor_property("prompt", False)
    fbx_options = unreal.FbxExportOption()
    fbx_options.set_editor_property("map_skeletal_motion_to_root", True)
    fbx_options.set_editor_property("export_source_mesh", False)
    task.set_editor_property("options", fbx_options)
    unreal.Exporter.run_asset_export_task(task)
    return os.path.exists(destination_path)


def get_texture_params(material):
    """
    Read textures from a material — works for MaterialInstance and plain Material.

    Priority:
    1. Named texture parameters via MaterialEditingLibrary (cleanest, has slot names)
    2. MI override values directly
    3. get_used_textures() on the material or its parent — catches hardcoded
       TextureSample nodes that aren't exposed as named parameters
    """
    slots = {}
    if material is None:
        return slots

    # ── 1. Named texture parameters ──────────────────────────────
    try:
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
        unreal.log_warning(f"[UE2Unity] get_texture_parameter_names failed for '{material.get_name()}': {e}")

    # ── 2. MI override values ─────────────────────────────────────
    class_name  = material.get_class().get_name()
    if "MaterialInstance" in class_name:
        try:
            mi = unreal.MaterialInstance.cast(material)
            if mi:
                for tp in mi.get_editor_property("texture_parameter_values"):
                    pname   = str(tp.get_editor_property("parameter_info").get_editor_property("name"))
                    texture = tp.get_editor_property("parameter_value")
                    if texture is not None:
                        slots[pname] = texture
            if slots:
                return slots
        except Exception as e:
            unreal.log_warning(f"[UE2Unity] MI override read failed for '{material.get_name()}': {e}")

    # ── 3. get_used_textures() — catches hardcoded TextureSample nodes ──
    # Works on both plain Material and MaterialInstance.
    # Walks the parent chain automatically so MI → parent graph textures appear.
    target = material
    try:
        # For an MI, also try reading from the parent material directly
        if "MaterialInstance" in class_name:
            mi = unreal.MaterialInstance.cast(material)
            if mi:
                parent = mi.get_editor_property("parent")
                if parent:
                    target = parent
    except Exception:
        pass

    try:
        textures = unreal.MaterialEditingLibrary.get_used_textures(target)
        for idx, texture in enumerate(textures):
            if texture is not None:
                # Auto-name by texture name since there's no parameter name available
                slots[texture.get_name()] = texture
        if slots:
            return slots
    except Exception as e:
        unreal.log_warning(f"[UE2Unity] get_used_textures failed for '{material.get_name()}': {e}")

    unreal.log_warning(f"[UE2Unity] No textures found for '{material.get_name()}'")
    return slots


def process_material_slots(component, textures_dir, exported_textures):
    """
    Read materials directly from the component so we get whatever is
    currently assigned — including any Material Instances set via the
    create_material_instances script or manually in the editor.
    """
    slot_entries = []
    num_slots = component.get_num_materials()

    for slot_idx in range(num_slots):
        # get_material reads from the component, not the mesh asset —
        # this is key, it sees the assigned MI not the original plain material
        material = component.get_material(slot_idx)
        mat_name = material.get_name() if material else "None"

        unreal.log(f"[UE2Unity]     Slot {slot_idx}: {mat_name}")

        tex_params    = get_texture_params(material)
        texture_files = []

        for slot_key, tex_asset in tex_params.items():
            tex_path = tex_asset.get_path_name()
            if tex_path not in exported_textures:
                tex_name     = tex_asset.get_name()
                png_filename = f"{tex_name}.png"
                png_path     = os.path.join(textures_dir, png_filename)
                ok = export_asset(tex_asset, png_path)
                exported_textures[tex_path] = png_filename if ok else None
                if ok:
                    unreal.log(f"[UE2Unity]       Texture [{slot_key}]: {png_filename}")
                else:
                    unreal.log_error(f"[UE2Unity]       FAILED texture: {tex_name}")

            exported_file = exported_textures.get(tex_path)
            if exported_file:
                texture_files.append({"param": slot_key, "file": exported_file})

        slot_entries.append({
            "slot_index":    slot_idx,
            "material_name": mat_name,
            "textures":      texture_files,
        })

    return slot_entries


def get_anims_for_skeleton(skeleton):
    if skeleton is None:
        return []
    ar = unreal.AssetRegistryHelpers.get_asset_registry()
    filter_ = unreal.ARFilter(
        class_names=["AnimSequence"],
        package_paths=["/Game"],
        recursive_paths=True,
    )
    results = []
    for ad in ar.get_assets(filter_):
        try:
            anim = ad.get_asset()
            if anim and anim.get_editor_property("skeleton") and \
               anim.get_editor_property("skeleton").get_path_name() == skeleton.get_path_name():
                results.append(anim)
        except Exception:
            continue
    return results


def export_selected():
    unreal.log("[UE2Unity] ── Starting export (selected actors) ─────────")

    try:
        subsystem = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
        selected  = subsystem.get_selected_level_actors()
    except Exception:
        selected  = unreal.EditorLevelLibrary.get_selected_level_actors()

    if not selected:
        unreal.log_warning("[UE2Unity] No actors selected.")
        return

    unreal.log(f"[UE2Unity] {len(selected)} actor(s) selected")

    safe_mkdir(EXPORT_DIR)
    meshes_dir     = os.path.join(EXPORT_DIR, "Meshes")
    textures_dir   = os.path.join(EXPORT_DIR, "Textures")
    animations_dir = os.path.join(EXPORT_DIR, "Animations")
    safe_mkdir(meshes_dir)
    safe_mkdir(textures_dir)
    safe_mkdir(animations_dir)

    manifest          = {"export_version": "1.4", "engine_version": "5.4", "assets": []}
    exported_meshes   = {}
    exported_textures = {}
    exported_anims    = {}

    for actor in selected:

        # ── Skeletal Mesh ─────────────────────────────────────────
        skmc = actor.get_component_by_class(unreal.SkeletalMeshComponent)
        if skmc is not None:
            skeletal_mesh = skmc.get_editor_property("skeletal_mesh")
            if skeletal_mesh is None:
                unreal.log_warning(f"[UE2Unity] '{actor.get_name()}' SkeletalMesh has no mesh assigned.")
                continue

            mesh_path = skeletal_mesh.get_path_name()
            mesh_name = skeletal_mesh.get_name()
            unreal.log(f"[UE2Unity] SkeletalMesh: {mesh_name}")

            if mesh_path not in exported_meshes:
                fbx_path = os.path.join(meshes_dir, f"{mesh_name}.fbx")
                ok = export_asset(skeletal_mesh, fbx_path)
                exported_meshes[mesh_path] = f"{mesh_name}.fbx" if ok else None
                unreal.log(f"[UE2Unity]   {'Mesh: ' + mesh_name + '.fbx' if ok else 'FAILED: ' + mesh_name}")

            # Animations
            skeleton      = skeletal_mesh.get_editor_property("skeleton")
            anim_sequences = get_anims_for_skeleton(skeleton)
            unreal.log(f"[UE2Unity]   {len(anim_sequences)} animation(s) found")

            anim_entries = []
            for anim_seq in anim_sequences:
                anim_path = anim_seq.get_path_name()
                anim_name = anim_seq.get_name()
                if anim_path not in exported_anims:
                    dst = os.path.join(animations_dir, f"{anim_name}.fbx")
                    ok  = export_animation_sequence(anim_seq, dst)
                    exported_anims[anim_path] = f"{anim_name}.fbx" if ok else None
                    if ok:
                        unreal.log(f"[UE2Unity]   Anim: {anim_name}.fbx")
                if exported_anims.get(anim_path):
                    anim_entries.append({
                        "anim_name": anim_name,
                        "fbx_file":  exported_anims[anim_path],
                    })

            # Materials — read from component so MI assignments are visible
            slot_entries = process_material_slots(skmc, textures_dir, exported_textures)

            manifest["assets"].append({
                "type":           "skeletal_mesh",
                "actor_name":     actor.get_name(),
                "mesh_name":      mesh_name,
                "fbx_file":       exported_meshes[mesh_path],
                "animations":     anim_entries,
                "material_slots": slot_entries,
            })
            continue

        # ── Static Mesh ───────────────────────────────────────────
        smc = actor.get_component_by_class(unreal.StaticMeshComponent)
        if smc is not None:
            static_mesh = smc.get_editor_property("static_mesh")
            if static_mesh is None:
                unreal.log_warning(f"[UE2Unity] '{actor.get_name()}' StaticMesh has no mesh assigned.")
                continue

            mesh_path = static_mesh.get_path_name()
            mesh_name = static_mesh.get_name()
            unreal.log(f"[UE2Unity] StaticMesh: {mesh_name}")

            if mesh_path not in exported_meshes:
                fbx_path = os.path.join(meshes_dir, f"{mesh_name}.fbx")
                ok = export_asset(static_mesh, fbx_path)
                exported_meshes[mesh_path] = f"{mesh_name}.fbx" if ok else None
                unreal.log(f"[UE2Unity]   {'Mesh: ' + mesh_name + '.fbx' if ok else 'FAILED: ' + mesh_name}")

            # Materials — read from component
            slot_entries = process_material_slots(smc, textures_dir, exported_textures)

            manifest["assets"].append({
                "type":           "static_mesh",
                "actor_name":     actor.get_name(),
                "mesh_name":      mesh_name,
                "fbx_file":       exported_meshes[mesh_path],
                "material_slots": slot_entries,
            })
            continue

        unreal.log_warning(f"[UE2Unity] '{actor.get_name()}' has no mesh component — skipping.")

    # Write manifest
    manifest_path = os.path.join(EXPORT_DIR, "manifest.json")
    with open(manifest_path, "w") as f:
        json.dump(manifest, f, indent=2)

    unreal.log(f"[UE2Unity] ── Done ──────────────────────────────────────")
    unreal.log(f"[UE2Unity] Meshes     : {len(exported_meshes)}")
    unreal.log(f"[UE2Unity] Textures   : {len(exported_textures)}")
    unreal.log(f"[UE2Unity] Animations : {len(exported_anims)}")
    unreal.log(f"[UE2Unity] Manifest   : {manifest_path}")
    unreal.log(f"[UE2Unity] ─────────────────────────────────────────────")


export_selected()
