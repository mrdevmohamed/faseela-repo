# Wasla

Wasla is a Qt-based desktop proxy configuration manager with a sing-box
backend. It is the independent successor of the Nekoray client, developed
at <https://github.com/mrdevmohamed/wasla>.

## Package status

The recipe currently packages Wasla's own Linux AppImage release
(`v2.0.0`) as a transitional binary bundle. The release asset filenames
still carry the in-app version `4.0.1-2024-12-12`; the pinned checksum in
the recipe is verified against that release asset. A source build is not
feasible yet: the tree has no Qt6 recipes, and the remaining build inputs
(yaml-cpp, zxing-cpp, the protobuf C++ runtime, unvendored Go modules)
have no recipes either.

The AppImage is extracted while building the package. Installed systems run
the preserved upstream `AppRun` bundle through `/usr/bin/wasla`, so the
system does not need AppImage FUSE support. The recipe deliberately disables
stripping, cleanup and package splitting to preserve the bundled Qt runtime
and upstream notices. The AppImage's own `.desktop` file is a stub, so the
recipe writes its own launcher and wrapper (forcing the bundled XCB QPA
plugin under Wayland, as the bundle ships no Wayland plugin).

## Install

Install the package with Nawa:

```sh
sudo nawa install wasla
```

Wasla is an optional application, not a separate ISO flavor. Install it
on either desktop with Nawa; no image rebuild is required.

The package does not enable a system service. Start Wasla from the
application menu or by running `wasla`.
