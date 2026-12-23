import sys

if len(sys.argv) == 3 and sys.argv[1] in ("--install-codec", "--play-codec"):
    import openh264
    openh264.helper(*sys.argv[1:])
elif sys.argv[1:] == ["--self-test"]:
    import test_local
else:
    from finch import main
    main()
