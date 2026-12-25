include Makefile

build/poses-bench: bench/poses.mm build/app/renderer.o build/app/snapshot.o $(if $(PBR_SRC),build/pbr-model.o)
	$(CXX) $(FLAGS) $(PBR_FLAGS) $^ -o $@ $(LIBS)
