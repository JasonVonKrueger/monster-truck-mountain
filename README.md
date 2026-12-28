# Monster Truck Mountain

A 3D monster truck game for kids: a flame-painted truck with a husky in the back, muddy mountain trails, jumps, animals, dinosaurs and Bigfoot. It runs in a web browser and inside Blender.

![The truck and the husky](preview.png)

## Play

**In a browser:** open `Coopers Truck.html`. It is one self-contained file and needs no server or internet connection.

**In Blender (5.3):** open `monster_truck_mountain.blend` and press **DRIVE** or **KIDS** in the 3D viewport header. If the buttons are missing, open `drive.py` in the Scripting tab and press Run; Blender blocks scripts in files until you allow them.

- **DRIVE**: you steer.
- **KIDS**: hold Space to go (or touch the screen in the browser). The truck steers itself. Hold Esc for a second to stop.

| Key (DRIVE) | Action |
|---|---|
| W / S or up / down | Gas / brake and reverse |
| A / D or left / right | Steer |
| Space | Brake |
| R | Reset onto the trail |
| C | Change camera |
| E | Wipers |
| H | Horn |
| M | Mute |
| Esc | Stop |

## Files

| File | Purpose |
|---|---|
| `build_*.py` | Generate the Blender scene |
| `drive.py` | The Blender game: physics, animals, sounds, controls |
| `monster_truck_mountain.blend` | The built scene, with a copy of `drive.py` inside |
| `browser source/` | The Three.js version, its exporter, bundler and physics test |
| `Coopers Truck.html` | The built browser game (generated, do not edit) |

## Rebuild the browser game

Needs Node.js and Blender 5.3. Run from the repository root, with `blender` on your PATH or replaced by its full path:

```sh
npm ci --prefix "browser source"
blender -b monster_truck_mountain.blend --python "browser source/export_from_blender.py" -- "browser source/data"
node "browser source/test_physics.mjs" "browser source/data"
node "browser source/build.mjs" "browser source" "Coopers Truck.html"
```

The export only reads the `.blend`. If just the JavaScript or `index.html` changed, existing exported data can be reused.

The physics test prints how far the browser truck strays from drives recorded in Blender. The 40-second KIDS drive should stay within a few centimetres. The scripted DRIVE run starts within millimetres and ends many metres apart; the test does not pass or fail by itself.

Keep `three` pinned: `world.js` patches its built-in shaders by text replacement, so a different version can break the visuals without an error.

## Rebuild the Blender scene

The scripts replace the parts of the scene they build, so work on a copy. Keep the `.blend` in this folder, because `build_bigfoot.py` reads `build_animals.py` from beside it. In Blender's Scripting tab, run in this order:

1. `build_terrain.py`
2. `build_truck.py`
3. `build_husky.py`
4. Put the current `drive.py` in the file as a text block named exactly `drive.py`, with Text > Register ticked
5. `build_animals.py`
6. `build_bigfoot.py`

Rerunning a step can remove later work: the terrain step replaces the whole scene, the truck step means rebuilding the husky, and the animals step deletes Bigfoot.

## Changing the game

- `drive.py` on disk and the copy inside the `.blend` are separate. After editing one, update the other; the game and the exporter use the embedded copy.
- Physics and animal behaviour exist in both `drive.py` and `browser source/` (`physics.js`, `animals.js`). Change both to keep the versions alike.
