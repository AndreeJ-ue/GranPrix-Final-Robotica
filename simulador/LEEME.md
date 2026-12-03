# Simulador Yahboom (de V2.5)

Solo los dos paquetes que hacen falta: `yahboomcar_sim` (simulador cinemático 2D, mundo `arena_rc1`) y `yahboomcar_description` (modelo del carrito para RViz). Los scripts y `WORKSPACE_SETUP.md` vienen de `microrospi5pc` de V2.5.

```bash
cd simulador/yahboomcar_ws
colcon build --symlink-install --packages-select yahboomcar_description yahboomcar_sim
source install/setup.bash
```

Ojo: `arena_rc1` está corrida +0,6 m (el carrito arranca en (1, 1, −π/2) = E1). Los tags virtuales (`v25/carrito/tags_virtuales.py`) ya publican la pose en el marco del circuito, sin el corrimiento.
