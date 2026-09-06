MAIN := Precalculo

.PHONY: all figuras indice limpa

# Compila o PDF completo. Na primeira vez, ou depois de mudar alguma
# figura mfpic, rode `make figuras` antes.
all:
	pdflatex -interaction=nonstopmode $(MAIN).tex
	pdflatex -interaction=nonstopmode $(MAIN).tex

# Regenera as figuras MetaPost em figuras/gerado/*.N a partir dos comandos
# mfpic dos capítulos. Necessário só quando uma figura muda ou quando as
# peças .N estão ausentes; do contrário, o PDF já compila sem esse passo.
figuras:
	pdflatex -interaction=nonstopmode $(MAIN).tex
	cd figuras/gerado && for f in *.mp; do mpost -interaction=nonstopmode "$$f" || true; done

# Regenera o índice remissivo (necessário após adicionar/editar \index{}).
indice:
	makeindex $(MAIN).idx
	pdflatex -interaction=nonstopmode $(MAIN).tex
	pdflatex -interaction=nonstopmode $(MAIN).tex

limpa:
	rm -f $(MAIN).aux $(MAIN).log $(MAIN).out $(MAIN).toc $(MAIN).idx $(MAIN).ind $(MAIN).ilg
