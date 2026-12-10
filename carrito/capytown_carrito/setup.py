from glob import glob

from setuptools import find_packages, setup

PKG = "capytown_carrito"

setup(
    name=PKG,
    version="0.1.0",
    packages=find_packages(exclude=["test"]),
    data_files=[
        ("share/ament_index/resource_index/packages", [f"resource/{PKG}"]),
        (f"share/{PKG}", ["package.xml"]),
        (f"share/{PKG}/config", glob("config/*.yaml")),
        (f"share/{PKG}/launch", glob("launch/*.py")),
        (f"share/{PKG}/web", glob("web/*")),
    ],
    install_requires=["setuptools"],
    zip_safe=True,
    tests_require=["pytest"],
    entry_points={"console_scripts": [
        f"vision_tag = {PKG}.vision_tag:main",
        f"piloto = {PKG}.piloto:main",
        f"vigilante = {PKG}.vigilante:main",
        f"puente_web = {PKG}.puente_web:main",
        f"registro = {PKG}.registro:main",
        f"capturar = {PKG}.capturar:main",
        f"calibrar_vision = {PKG}.calibrar_vision:main",
        f"banco = {PKG}.banco:main",
        f"adaptador_sim = {PKG}.adaptador_sim:main",
        f"prueba_tramo = {PKG}.prueba_tramo:main",
        f"relevo_odom = {PKG}.relevo_odom:main",
    ]},
)
