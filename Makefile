.PHONY: test run sweep ci visuals

test:
	python3 -m unittest discover -s tests -v

run:
	python3 -m agent_economy run --seeds 30 --json results.json

sweep:
	python3 -m agent_economy sweep --seeds 10

ci: test
	python3 -m agent_economy run --seeds 3 --ticks 600 --warmup 100 --tail 50

visuals: run
	uv run --with pillow python -m viz.render
