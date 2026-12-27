# Fleet settings for Claudeminions.
FLEET_BASE=main
# Only the tests a change can reach. The map maker's and the tuner's are slow and stand alone.
FLEET_GATE="HEAVY_NOBROWSER=1 HEAVY_MEM_MAX=6G heavy scripts/gate.sh"
# After merges: everything, the real game included.
FLEET_AFTER_MERGE="scripts/set_up_tree.sh && HEAVY_NOBROWSER=1 HEAVY_MEM_MAX=8G DOMINIONS_GAMES=6 heavy scripts/gate.sh --all"
FLEET_SETUP="scripts/set_up_tree.sh"
FLEET_EFFORT="medium"
# Test games need the installed Dominions, which only the host with this tag has.
FLEET_NEEDS="gpu"
