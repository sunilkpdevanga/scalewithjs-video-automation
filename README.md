# scalewithjs-video-automation

Automated production and review of educational technology videos. `episode_generator.py`
creates validated scripts and timed visual rules; `director.py` maps spoken word timings
to procedural scenes, while `world_plates.py` uses Blender for persistent animated scenes.
Rendered world footage is checked against its narration by `rendered_semantics.py`.

Run the unit suite with `python -m unittest -v`. Run the 100-script generation, rendering,
and semantic-routing regression with `python regression_100.py`.
