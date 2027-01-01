BLENDER ?= blender
FLAGS = -b --factory-startup --python-exit-code 1

.PHONY: build test demo

build:
	mkdir -p dist
	$(BLENDER) -b --command extension build --source-dir quadrafit --output-dir dist
	$(BLENDER) -b --command extension validate dist/quadrafit-0.20.0.zip
	$(BLENDER) -b --command extension build --source-dir quadrazone --output-dir dist
	$(BLENDER) -b --command extension validate dist/quadrazone-1.4.3.zip
	$(BLENDER) -b --command extension build --source-dir quadraclean --output-dir dist
	$(BLENDER) -b --command extension validate dist/quadraclean-1.3.3.zip

	mkdir -p dist/quadratexture
	cp quadratexture/__init__.py quadratexture/blender_manifest.toml quadraclean/atlas.py quadraclean/surface.py quadraclean/LICENSE dist/quadratexture/
	$(BLENDER) -b --command extension build --source-dir dist/quadratexture --output-dir dist
	$(BLENDER) -b --command extension validate dist/quadratexture-1.3.0.zip

test:
	$(BLENDER) $(FLAGS) -P tests/smoke.py
	$(BLENDER) $(FLAGS) -P tests/advanced.py
	$(BLENDER) $(FLAGS) -P tests/repair.py
	$(BLENDER) $(FLAGS) -P tests/fragmented.py
	$(BLENDER) $(FLAGS) -P tests/biped.py
	$(BLENDER) $(FLAGS) -P tests/ai_parts.py
	$(BLENDER) $(FLAGS) -P tests/zones.py
	$(BLENDER) $(FLAGS) -P tests/holes.py
	$(BLENDER) $(FLAGS) -P tests/clean.py
	$(BLENDER) $(FLAGS) -P tests/atlas.py
	$(BLENDER) $(FLAGS) -P tests/recovery.py
	$(BLENDER) $(FLAGS) -P tests/seams.py
	$(BLENDER) $(FLAGS) -P tests/adaptive.py
	$(BLENDER) $(FLAGS) -P tests/facial.py
	$(BLENDER) $(FLAGS) -P tests/expressions.py
	$(BLENDER) $(FLAGS) -P tests/junctions.py
	$(BLENDER) $(FLAGS) -P tests/bilateral.py
	$(BLENDER) $(FLAGS) -P tests/detail.py
	$(BLENDER) $(FLAGS) -P tests/fairing.py
	$(BLENDER) $(FLAGS) -P tests/paths.py
	$(BLENDER) $(FLAGS) -P tests/organic.py

demo:
	$(BLENDER) $(FLAGS) -P tests/demo.py
	$(BLENDER) $(FLAGS) -P tests/organic.py -- --demo

.PHONY: linea test-linea
linea:
	mkdir -p dist/linea
	cp linea/__init__.py linea/blender_manifest.toml linea/weave.py linea/worker.py linea/lathe.py linea/contours.py quadrafit/facial.py dist/linea/
	cp quadrafit/flow.py quadrafit/cage.py quadrafit/symmetry.py quadrafit/repair.py quadrafit/reconstruct.py quadrafit/LICENSE dist/linea/
	$(BLENDER) -b --command extension build --source-dir dist/linea --output-dir dist
	$(BLENDER) -b --command extension validate dist/linea-1.1.0.zip

test-linea: linea
	$(BLENDER) $(FLAGS) -P tests/linea.py
	$(BLENDER) $(FLAGS) -P tests/linea_flow.py
	$(BLENDER) $(FLAGS) -P tests/linea_profiles.py
