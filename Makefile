# Per-user by default; system-wide: sudo make install PREFIX=/usr/local
PREFIX ?= $(HOME)/.local
APP_ID  = io.github._7yrv0id.hyprtack
BINDIR  = $(PREFIX)/bin
LIBDIR  = $(PREFIX)/lib/hyprtack
DBUSDIR = $(PREFIX)/share/dbus-1/services

.PHONY: install uninstall test

install:
	install -d "$(DESTDIR)$(BINDIR)" "$(DESTDIR)$(LIBDIR)/hyprtack" "$(DESTDIR)$(DBUSDIR)"
	install -m755 bin/hyprtack "$(DESTDIR)$(BINDIR)/hyprtack"
	install -m644 hyprtack/*.py "$(DESTDIR)$(LIBDIR)/hyprtack/"
	sed 's|@BINDIR@|$(BINDIR)|' data/$(APP_ID).service.in > "$(DESTDIR)$(DBUSDIR)/$(APP_ID).service"

uninstall:
	rm -f "$(DESTDIR)$(BINDIR)/hyprtack" "$(DESTDIR)$(DBUSDIR)/$(APP_ID).service"
	rm -rf "$(DESTDIR)$(LIBDIR)"

test:
	python3 -m unittest discover -s tests -t .
