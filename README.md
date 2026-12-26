# Muro de blocos

Dois programas com a mesma geometria: `PROGRAMA_GEO5.bat` (GEO5 2024 Masonry Wall) e `PROGRAMA_PLAXIS.bat` (PLAXIS 2D 2024.2).

## GEO5

Muro de arrimo de blocos armados sobre sapata de concreto: entrada, cálculo manual e memória em estilo ABNT.

* `PROGRAMA_GEO5.bat`: abre a interface no navegador. As medidas podem ser digitadas direto no desenho, e há uma vista 3D.
* `python programa_geo5.py --entrada exemplos/exemplo_generico.json --so-calculo`: cálculo e memória.
* `python testes/test_calculo.py`: testes do cálculo.

Formas do muro (quadro Geometry): uma ou duas larguras de bloco, com ou sem dente. Terreno (quadro Terrain): as onze
figuras do GEO5. Com terreno horizontal o empuxo é o de Rankine; nos outros casos, o método da cunha (`muro/cunha.py`).

## Otimizador (opcional)

Aba separada na tela do programa do GEO5. O usuário informa as faixas das medidas e da armadura; cada combinação passa pelo mesmo cálculo
manual, e as que atendem a tudo são comparadas por consumo e por folga. O menor consumo não é tratado como o melhor.

* Arquivos: `muro/otimizador.py` (busca e critérios), `muro/otimizador_relatorio.py` (relatório ABNT), `interface/otimizador.js` (aba).
  Sem eles, o programa funciona igual: o servidor só os procura quando a tela pede.
* Folga: FS / FS mínimo − 1, ou limite / valor − 1. A que governa é a menor entre as verificações que mudam dentro das faixas.
* Consumo: custo por metro com os preços do usuário. Sem preços, a média das razões entre o consumo de cada material (alvenaria, concreto,
  aço) e o menor consumo achado.
* Referências na fronteira entre consumo e folga: econômica (menor consumo), conservadora (maior folga) e equilibrada (a mais perto do ponto
  ideal, com os dois eixos de 0 a 1). O usuário pode escolher qualquer ponto da fronteira.
* A altura da parede não varia. Quando a altura da sapata muda, D muda junto, para o terreno da frente ficar na mesma cota.
* Com terreno inclinado, o empuxo de cada plano é calculado uma vez e guardado (`c["memo"]` em `calculo.py`).
* `python testes/test_otimizador.py`: testes do módulo.

## Estabilidade global no Slide

O botão "Verificar estabilidade global" monta o modelo do Slide 6.0 com a seção, os solos, o nível d'água e a sobrecarga e o abre pronto
para calcular. O muro entra como Infinite Strength. O módulo é a pasta `slide_global`, igual à do muro de gravidade (ver
`slide_global/LEIA.md`); `muro/para_slide.py` é o adaptador deste app.

* Se a resistência na frente não é considerada, o programa pergunta a altura de solo na frente só para o modelo do Slide (zero: terreno na
  cota da base). Com água, pergunta também o nível d'água na frente.
* O cálculo manual deste app não tem estabilidade global, então não há FS para comparar com o do Slide.
* Rode também a busca não circular: nos oito muros de `testes/conferir_slide.py`, ela deu FS de 8% a 19% menor que a circular.
* `python testes/test_slide.py`: confere os arquivos sem abrir o Slide.
* `python testes/conferir_slide.py`: calcula oito muros no Slide real, sem janela. Em 26/12/2026, o Bishop do Slide ficou de 0,05% a 0,55%
  acima do refeito à parte no mesmo círculo. Uma grelha com 1·H a mais de cada lado e 40 intervalos muda o FS em menos de 0,4%.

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
* Ponta e talão da sapata: conferidos em 26/12/2026 com o Wall jump check e o Wall heel check, em dois muros (`testes/test_calculo.py`). Na
  ponta, os esforços são iguais aos do GEO5: tensão média se a resultante cai do lado do talão, sem descontar o peso próprio. No talão, o
  momento ficou até 3% acima.

## PLAXIS 2D

* `PROGRAMA_PLAXIS.bat`: interface no navegador. `python programa_plaxis.py --entrada exemplos/exemplo_plaxis.json`: direto pelo terminal.
* Senha do servidor de scripts: na tela, em `windows/senha_plaxis.txt` (fora do git) ou na variável `PLAXIS_PASSWORD`.
* `muro/plaxis/`: `entrada.py` (campos), `modelo.py` (regiões, interfaces e fases), `extrair.py` (Output), `contato.py` (tensões das
  interfaces viram N, V e M por equilíbrio), `verificar.py`, `croquis.py`, `memoria.py`, `trava.py` (vez no PLAXIS).
* Modelo: parede, sapata e dente são volumes elásticos Non-porous, com interfaces Custom em todo o contorno. O terreno começa na cota
  da base (K0 procedure) e o aterro sobe em camadas. Depois vêm a sobrecarga, a água e a Safety.
* O contorno do muro é percorrido num sentido só. O sinal do cisalhamento lido no Output é o que fecha o equilíbrio do muro, e o
  resíduo sai na memória.
* Não há FS ao tombamento, escolha de empuxo ativo ou em repouso, nem corte em terreno natural.
* `python testes/rodar.py`: todos os testes, em paralelo. Os do PLAXIS usam um `plxscripting` falso (`testes/fakes`), com as tensões do
  cálculo analítico. `python testes/simular_plaxis.py` gera a memória completa assim.
* `python testes/conferir_plaxis.py`: cinco muros no PLAXIS real. Ele abre e fecha o próprio PLAXIS, quando nenhum outro está aberto.

Casos calculados em 25/12/2026 (B = 2,2 m a 2,7 m, H = 2,4 m, sobrecarga de 10 kPa). O resíduo é o do equilíbrio das forças lidas no contorno:

| Caso | ΣMsf | Resíduo |
|---|---|---|
| Simples, Mohr-Coulomb | 1,63 | 0,8% |
| Sem solo na frente, Hardening Soil | 1,47 | 0,5% |
| Talude subindo | 1,49 | 0,8% |
| Duas larguras, dente e água | 2,19 | 2,3% |
| Degrau atrás (outra parede) | 1,62 | 1,1% |

* Subpressão no caso com água: 25,43 kN/m no PLAXIS e à mão.
* LogInfo 103 é parada numérica do avanço da carga: a fase é refeita com o Arc-length control desligado (Reference Manual, 7.8.2).
* No Staged construction, `setmaterial` numa fase pede o cluster pelo nome (`getattr(g_i, nome)`), e não o objeto criado em Structures.
