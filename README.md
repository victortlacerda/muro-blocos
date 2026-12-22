# Muro de blocos · GEO5 2024 Masonry Wall

Muro de arrimo de blocos armados sobre sapata de concreto: entrada, cálculo manual e memória em estilo ABNT.

* `PROGRAMA_GEO5.bat`: abre a interface no navegador. As medidas podem ser digitadas direto no desenho, e há uma vista 3D.
* `python programa_geo5.py --entrada exemplos/exemplo_generico.json --so-calculo`: cálculo e memória.
* `python testes/test_calculo.py`: testes do cálculo.

Formas do muro (quadro Geometry): uma ou duas larguras de bloco, com ou sem dente. Terreno (quadro Terrain): as onze
figuras do GEO5. Com terreno horizontal o empuxo é o de Rankine; nos outros casos, o método da cunha (`muro/cunha.py`).

## Conferência no GEO5

O programa leva o caso ao Masonry Wall, calcula, lê o relatório e põe a tabela de comparação na memória. O caminho está
descrito no começo de `muro/geo5/masonry.py`. Enquanto ele roda, não use o mouse nem o teclado.

* `python testes/conferir_geo5.py`: roda no GEO5 uma bateria de muros (formas, terrenos, água, resistência na frente).
* O GEO5 dimensiona a parede com empuxo em repouso, e esse é o padrão do cálculo manual. Ele usa γM = 1,8 fixo.
* Com duas larguras, a parte de baixo no GEO5 são dois blocos lado a lado: um de largura t e outro que completa t2.
* Num degrau do terreno (outra parede atrás), o cálculo manual não conta o alívio do empuxo.
* Terreno inclinado ou quebrado, com talão: dois métodos, a cunha (`cunha.py`) e a envoltória das retas do terreno, que é o do GEO5
  (`retas.py`). Vale o de menor folga. Nos oito casos de `testes/conferir_geo5.py`, os FS ao deslizamento e ao tombamento não passam dos
  do GEO5 em mais de 0,4%.
* Na cunha, o empuxo no talão usa o menor δ entre a inclinação média do terreno e a que sai do plano inclinado do talão ao muro,
  procurado para dar o maior empuxo (`cunha.plano_talao`). Com o terreno descendo, δ fica negativo.
* A adesão na base age na largura B − 2|e|, como no GEO5.
* Com água, o GEO5 não conta o peso da água sobre o talão. A tabela de comparação segue a convenção dele.
* O dente da sapata entra só com o peso no cálculo manual.
