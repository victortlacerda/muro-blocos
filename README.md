# Muro de blocos · GEO5 2024 Masonry Wall

Muro de arrimo de blocos armados sobre sapata de concreto: entrada, cálculo manual e memória em estilo ABNT.

* `PROGRAMA_GEO5.bat`: abre a interface no navegador. As medidas podem ser digitadas direto no desenho, e há uma vista 3D.
* `python programa_geo5.py --entrada exemplos/exemplo_generico.json --so-calculo`: cálculo e memória, sem o GEO5.
* `python testes/test_calculo.py`: testes do cálculo.

Formas do muro (quadro Geometry): uma ou duas larguras de bloco, com ou sem dente. Terreno (quadro Terrain): as onze
figuras do GEO5. Com terreno horizontal o empuxo é o de Rankine; nos outros casos, o método da cunha (`muro/cunha.py`).

**Falta:** a conferência no GEO5 (`muro/geo5/masonry.py` ainda não existe; o botão correspondente dá erro).

O que já se sabe do Masonry Wall: o Paste data traz perfil, solos e sobrecarga do Sheeting Check. No menu Input, a
posição de cada quadro é: 3 Types of blocks, 4 Geometry, 5 Material, 9 Foundation, 11 Water, 12 Surcharge,
13 FF resistance, 17 Stage settings. No menu Analysis: 1 Verification, 2 Bearing cap., 3 Dimensioning (4 abre o
Slope Stability). O arquivo nativo é `.grm`. O GEO5 usa um só peso específico para a parede e a sapata.
