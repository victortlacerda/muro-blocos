# slide_global: botão "Verificar estabilidade global"

Monta o modelo do Slide 6.0 com os dados do projeto e o abre pronto para calcular. A pasta não importa nada do app: cada app
escreve só um adaptador.

Situação: testado no Slide 6.0 real em 26/12/2026.

* 12 modelos calculados (água, água livre na frente, talude com q = 0 e 60 kPa, degrau, fundo inclinado, sobrecarga na frente, busca
  circular e não circular). No mesmo círculo, o Bishop simplificado do Slide ficou de 0,0 a 0,6 % acima do refeito à parte com os
  dados do arquivo. Fora dessa conta: a água livre na frente, em que o Slide dá FS 13 % maior porque conta o empuxo dessa água.
* O botão abriu o modelo na janela do Slide, com materiais, NA, cargas e linha de foco certos, e o cálculo pelo menu funcionou.
* `testes/slide_global.py` confere os arquivos sem precisar do Slide.

## Como levar a outro app

1. Copie a pasta `slide_global` inteira, sem mudar nada nela, para a raiz do app. Precisa de `shapely>=2.1`, `numpy` e `matplotlib`.
2. Escreva o adaptador do app, a partir de `muro/para_slide.py`, com três funções:
   * `campos(caso)`: campos só deste app na janela (pode devolver `[]`);
   * `pendencias(caso, respostas)`: o que falta, `[{id, onde, rotulo, un, sugestao, dica}]`. Com `onde = "caso"`, `id` é o caminho
     do campo no caso (`camadas.0.phi`) e a resposta vai para o formulário; com `onde = "slide"`, ela vale só para o modelo;
   * `dados(caso, op, respostas)`: o projeto no formato abaixo.
3. No servidor, duas rotas:
   ```python
   # GET /slide_global.js
   self._enviar(slide_global.tela(), "text/javascript; charset=utf-8")
   # POST /api/slide_global  (slide_global.ErroSlide é um ValueError: devolva {"erro": texto} com código 400)
   self._json(slide_global.atender(corpo, para_slide, PASTA_DE_RESULTADOS))
   ```
4. Na página, `<script src="slide_global.js"></script>`, um botão e
   ```js
   SlideGlobal.iniciar({ botao, caso: () => caso, gravar: (c, mudou) => { /* c: o caso com as respostas; mudou: refazer o formulário */ } });
   ```
   O texto opcional `muro` troca a frase que explica como o muro entra no modelo.
5. Copie `testes/slide_global.py` e troque os casos.

## Formato de `dados`

Metros, kN, graus. `x` positivo para o terrapleno, `y` para cima.

| Chave | O que é |
|---|---|
| `nome`, `avisos` | título do modelo e avisos para a tela (opcional) |
| `H`, `topo` | altura do muro, da base ao topo, e cota y do topo |
| `pe`, `tras` | cantos da base, na frente e atrás: `(x, y)` |
| `superficie` | linha do terreno e do muro à vista, da frente para trás. O primeiro ponto segue na horizontal até a borda; o último só dá a direção do trecho final |
| `muro` | `[{material, pts}]`, um ou mais blocos |
| `trechos` | `[{material, pts}]`: solos fora do perfil de camadas, como o da frente ou um reaterro (podem passar da borda) |
| `camadas` | `[{material, y_base}]`, de cima para baixo; a última vai até o fundo |
| `materiais` | `{chave: {nome, gamma, gamma_sat, c, phi}}`. Muro monolítico: `{nome, gamma, infinito: True}`. `agua: False` tira a poropressão do material |
| `na` | pontos do NA, da frente para trás, prolongados na horizontal até as bordas; `None` sem água |
| `gamma_w` | peso específico da água |
| `cargas` | `[{nome, x1, x2, q}]`, verticais, em kPa por metro na horizontal; `None` leva até a borda |
| `circulo` | círculo crítico do cálculo manual `{xc, yc, r, x1, x2, FS}` ou `None`. Aumenta a grelha e o contorno se preciso |

Gabião: use o corpo como Mohr-Coulomb (`c` e `phi` no material do muro). Aí as superfícies podem atravessar o corpo; para
analisá-las, escolha "todas" em "Superfícies analisadas".

## O que o modelo leva

* Os nove métodos do Slide 6.0, com GLE/Morgenstern-Price em half-sine; direção da direita para a esquerda.
* Grid Search com linha de foco sob o canto de trás da base, ou Path Search com Optimize e profundidade mínima.
* Peso natural acima do NA e saturado abaixo (Saturated Unit Weight).
* Carga em trecho inclinado: ângulo 270° (vertical) e valor q·cos β, porque o Slide conta a carga por metro de trecho. Medido no
  Slide real com q de 56, 60 e 300 kPa em talude de 21,8°: FS igual ao Bishop refeito à parte, até 0,2 %. Com 270° + β, a carga
  empurra contra o terreno e o FS sai alto demais (1,50 em vez de 1,37).
