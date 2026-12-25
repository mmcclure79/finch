import sys

if sys.argv[1:] == ["--self-test"]:
    import test_local
else:
    # Legacy Qt packaging is independent of the Windows CEF source launcher.
    from finch import qt_main
    qt_main()
