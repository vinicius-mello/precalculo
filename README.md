# Exercícios de Pré-Cálculo

Tradução e adaptação para português, pelo Grupo do Pré-Cálculo/UFBA, da coletânea
de exercícios do livro [*Precalculus, 3rd Edition*](http://stitz-zeager.com/) de
Carl Stitz e Jeff Zeager, disponibilizado sob a licença
[Creative Commons (CC BY-NC-SA 3.0)](http://creativecommons.org/licenses/by-nc-sa/3.0/deed.en_US).

O documento principal é `Precalculo.tex`; ele monta o livro completo a partir
dos capítulos em `capitulos/`.

## Estrutura do projeto

```
Precalculo.tex              documento mestre (título, sumário, montagem dos capítulos)
capitulos/
  01-fundamentos/            Intervalos, Relações, Funções, Transformações...
  02-polinomios-racionais/   Funções afim, quadrática, polinomiais, racionais...
  03-exponencial-logaritmo/  Exponencial, Logaritmo e aplicações
  04-trigonometria/          Ângulos, círculo unitário, identidades, gráficos...
figuras/
  gerado/                    figuras MetaPost (.mp regenerado a cada build; peças .N versionadas)
  fotos/                     fotografias usadas em alguns exercícios de aplicação
legado/                      material superado, mantido só como referência histórica
```

Cada capítulo é um arquivo `NomeDoCapitulo_ex.tex`, incluído em `Precalculo.tex`
via `\input`. Um resumo de 3–5 frases foi escrito para cada capítulo e aparece
em uma caixa destacada logo após o título, dentro do próprio `Precalculo.tex`.

## Como compilar

Requer uma distribuição TeX com `pdflatex`, `mpost` e `makeindex` (ex.: TeX Live).

```
make            # compila o PDF (duas passadas de pdflatex)
make indice     # regenera o índice remissivo, se \index{} mudou
make figuras    # regenera as figuras MetaPost em figuras/gerado/, se algum
                #   mfpic mudou ou as peças .N estiverem ausentes
make limpa      # remove os artefatos de compilação (.aux, .log, .out, .toc, ...)
```

Na prática, para a maioria das edições de texto (que não mexem em figuras),
`make` sozinho já basta.

## Adicionando ou editando um capítulo

1. Coloque o arquivo `NovoCapitulo_ex.tex` na pasta da parte temática correspondente
   em `capitulos/`.
2. Em `Precalculo.tex`, adicione `\chapter{Título}`, `\label{NovoCapitulo}`, a caixa
   `\begin{resumo}...\end{resumo}` e `\input{capitulos/.../NovoCapitulo_ex}` no
   lugar desejado — não é preciso `\newpage` manual, `\chapter` já inicia página nova.
3. Se o capítulo tiver figuras mfpic, a primeira linha do arquivo deve ser
   `\opengraphsfile{figuras/gerado/NovoCapitulo}` (mesmo padrão dos demais).
4. Rode `make figuras` uma vez para gerar as peças da figura, depois `make`.

## Notas sobre a pasta `legado/`

- `main.tex`: versão antiga e incompleta do documento mestre (sem trigonometria),
  superada por `Precalculo.tex`. Mantida só para referência.
- `GraphsofFunctions_ex.tex`: rascunho de tradução abandonado do capítulo de
  Gráficos de Equações, substituído por `capitulos/01-fundamentos/GraphsofEquations_ex.tex`.
