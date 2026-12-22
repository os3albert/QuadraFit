BLENDER ?= blender
FLAGS = -b --factory-startup --python-exit-code 1

.PHONY: build test demo

build:
	mkdir -p dist
	$(BLENDER) -b --command extension build --source-dir quadrafit --output-dir dist
	$(BLENDER) -b --command extension validate dist/quadrafit-0.9.0.zip
	$(BLENDER) -b --command extension build --source-dir quadrazone --output-dir dist
	$(BLENDER) -b --command extension validate dist/quadrazone-1.1.0.zip
	$(BLENDER) -b --command extension build --source-dir quadraclean --output-dir dist
	$(BLENDER) -b --command extension validate dist/quadraclean-1.0.0.zip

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
	$(BLENDER) $(FLAGS) -P tests/organic.py

demo:
	$(BLENDER) $(FLAGS) -P tests/demo.py
	$(BLENDER) $(FLAGS) -P tests/organic.py -- --demo
