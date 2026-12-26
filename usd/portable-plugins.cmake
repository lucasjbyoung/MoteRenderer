# OpenUSD reads the plug-in path during library initialisation, before main().
# No environment variable name for this isolated reader. The helper registers
# the bundled index explicitly. Leave all other SDKs and source files alone.
cmake_language(DEFER CALL target_compile_definitions plug PRIVATE "PXR_PLUGINPATH_NAME=")
