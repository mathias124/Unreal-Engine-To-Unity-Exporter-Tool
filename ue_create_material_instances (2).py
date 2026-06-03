"""
UE2Unity — Create & Assign Material Instances
Unreal Engine 5.4 - Python Script

HOW TO USE:
  1. Select one or more actors in the Viewport
  2. Tools > Execute Python Script > select this file
"""

import unreal


def create_and_assign_material_instances():
    unreal.log("[UE2Unity] ── Create & Assign Material Instances ──────────")

    try:
        subsystem = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
        selected  = subsystem.get_selected_level_actors()
    except Exception:
        selected  = unreal.EditorLevelLibrary.get_selected_level_actors()

    if not selected:
        unreal.log_warning("[UE2Unity] No actors selected.")
        return

    asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
    converted   = 0
    skipped     = 0

    for actor in selected:
        skmc = actor.get_component_by_class(unreal.SkeletalMeshComponent)
        smc  = actor.get_component_by_class(unreal.StaticMeshComponent)

        if skmc:
            mesh_asset = skmc.get_editor_property("skeletal_mesh")
            component  = skmc
        elif smc:
            mesh_asset = smc.get_editor_property("static_mesh")
            component  = smc
        else:
            unreal.log_warning(f"[UE2Unity] '{actor.get_name()}' — no mesh component.")
            continue

        if mesh_asset is None:
            continue

        num_slots = component.get_num_materials()
        unreal.log(f"[UE2Unity] '{mesh_asset.get_name()}' — {num_slots} slot(s)")

        for slot_idx in range(num_slots):
            material = component.get_material(slot_idx)
            if material is None:
                continue

            class_name = material.get_class().get_name()
            if "MaterialInstance" in class_name:
                unreal.log(f"[UE2Unity]   Slot {slot_idx}: already instance — skip")
                skipped += 1
                continue

            mat_name     = material.get_name()
            package_path = "/".join(material.get_path_name().split("/")[:-1])
            inst_name    = f"MI_{mat_name}"
            inst_path    = f"{package_path}/{inst_name}"

            # Create or load the MI
            mi = unreal.EditorAssetLibrary.load_asset(inst_path)
            if mi is None:
                try:
                    mi = asset_tools.create_asset(
                        inst_name, package_path,
                        unreal.MaterialInstanceConstant,
                        unreal.MaterialInstanceConstantFactoryNew()
                    )
                    mi.set_editor_property("parent", material)
                    unreal.EditorAssetLibrary.save_asset(inst_path)
                    unreal.log(f"[UE2Unity]   Created {inst_name}")
                except Exception as e:
                    unreal.log_error(f"[UE2Unity]   Failed to create MI: {e}")
                    continue

            # ── Assign via StaticMesh/SkeletalMesh set_material API ──
            # This is the correct persistent assignment — not component.set_material
            try:
                if skmc:
                    unreal.SkeletalMesh.set_material(mesh_asset, slot_idx, mi)
                else:
                    unreal.StaticMesh.set_material(mesh_asset, slot_idx, mi)

                unreal.EditorAssetLibrary.save_asset(mesh_asset.get_path_name())
                unreal.log(f"[UE2Unity]   Slot {slot_idx} → {inst_name} ✓")
                converted += 1

            except Exception as e:
                unreal.log_error(f"[UE2Unity]   set_material failed on slot {slot_idx}: {e}")

    unreal.log(f"[UE2Unity] ── Done — converted: {converted}, skipped: {skipped} ──")


create_and_assign_material_instances()
