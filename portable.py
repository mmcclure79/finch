import sys

if sys.argv[1:] == ["--self-test"]:
    import test_local
else:
    from finch import main
    main()
