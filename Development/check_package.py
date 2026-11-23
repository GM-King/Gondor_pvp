"""Validate the inputs to CurseForge's native packager from a Git snapshot."""

import argparse
from pathlib import PurePosixPath
import re
import subprocess
from tempfile import TemporaryFile
from zipfile import ZipFile


PACKAGE = "Gondor_PvP"
MEDIA = {
    "Chopper.tga", "Horde.tga", "KoSAlert.ogg", "KoSCrosshair.tga",
    "KoSOrc.tga", "KoSTrophyTrio.tga", "Murloc.tga", "Peon.tga",
    *(f"Cards/atlas_{index:02}.tga" for index in range(1, 19)),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_pkgmeta(text):
    # Gondor PvP uses only flat settings and an ignore list of literal paths.
    settings = {}
    ignored = set()
    key = None
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        if key == "ignore" and line.startswith("    - "):
            path = line[6:]
            require(re.fullmatch(r"[\w./-]+", path), f"Unsupported ignore path: {path}")
            ignored.add(path)
            continue
        match = re.fullmatch(r"(package-as|enable-nolib-creation|manual-changelog|ignore): *(.*)", line)
        require(match, f"Unsupported .pkgmeta entry: {line}")
        key, value = match.groups()
        require(key not in settings, f"Duplicate .pkgmeta key: {key}")
        settings[key] = value
    require(settings == {"package-as": PACKAGE, "enable-nolib-creation": "no",
                         "manual-changelog": "CHANGELOG.txt", "ignore": ""},
            "Expected one Gondor_PvP package and a literal ignore list")
    return ignored


def validate(source, tag):
    files = {entry.filename for entry in source.infolist() if not entry.is_dir()}
    for path in files:
        name = PurePosixPath(path).name.lower()
        require(name != ".env" and not name.startswith(".env."),
                "An environment file is tracked in Git")

    ignored = read_pkgmeta(source.read(".pkgmeta").decode("utf-8"))
    notes = source.read("CHANGELOG.txt").decode("utf-8").splitlines()
    require(notes and re.fullmatch(r"Gondor PvP v\d+\.\d+\.\d+", notes[0]),
            "Start CHANGELOG.txt with the stable release version")
    notes_tag = notes[0].split()[-1]
    require(tag is None or tag == notes_tag, "Changelog version differs from release tag")
    tag = notes_tag
    require(any(line.startswith("- ") and line[2:].strip() for line in notes[1:]),
            "Include player-facing release notes in CHANGELOG.txt")
    packaged = {
        f"{PACKAGE}/{path}" for path in files
        if not any(part.startswith(".") for part in path.split("/"))
        and not any(path == item or path.startswith(f"{item}/") for item in ignored)
    }
    toc_path = f"{PACKAGE}.toc"
    toc = source.read(toc_path).decode("utf-8").replace("\r\n", "\n")
    # Exercise the version markers using the release tag in place of CurseForge's token.
    toc, removed = re.subn(r"(?ms)^#@do-not-package@\n.*?^#@end-do-not-package@\n", "", toc)
    require(removed == 1, "Expected one local-only TOC version block")
    marker = "#@non-debug@\n# ## Version: @project-version@\n#@end-non-debug@"
    require(toc.count(marker) == 1, "Expected the packager's tag-derived TOC version block")
    toc = toc.replace(marker, f"## Version: {tag}")
    require(re.findall(r"(?m)^## Version:\s*(\S+)", toc) == [tag], "Invalid packaged TOC version")
    require(re.findall(r"(?m)^## Interface:\s*(\S+)", toc) == ["16001"], "Expected WoW Forever 16001")

    modules = {
        line.strip().replace("\\", "/") for line in toc.splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    }
    require({"Core.lua", "CardCatalog.lua"} <= modules, "Required addon modules are missing from the TOC")
    for path in modules:
        parts = PurePosixPath(path).parts
        require(path.endswith(".lua") and (len(parts) == 1 or (len(parts) == 2 and parts[0] == "Libs"))
                and not path.startswith(".") and ".." not in parts, f"Unexpected TOC module: {path}")
    expected = {
        f"{PACKAGE}/{path}" for path in modules | {
            toc_path, "CHANGELOG.txt", "README.md", "Libs/Ace-LICENSE.txt", "Libs/THIRD_PARTY.md",
            *(f"Media/{name}" for name in MEDIA),
        }
    }
    require(packaged == expected,
            f"Invalid package contents. Missing: {sorted(expected - packaged)}. Unexpected: {sorted(packaged - expected)}.")
    for path in expected:
        member = source.getinfo(path.removeprefix(f"{PACKAGE}/"))
        require(member.file_size > 0, f"Empty package file: {path}")
    print(f"Validated {len(expected)} files for {PACKAGE} {tag} (WoW Forever 16001).")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", default="HEAD", help="Git snapshot to validate")
    parser.add_argument("--tag", help="Version substituted by CurseForge")
    args = parser.parse_args()
    if args.tag and not re.fullmatch(r"v\d+\.\d+\.\d+(?:-[A-Za-z0-9][A-Za-z0-9.-]*)?", args.tag):
        parser.error("expected a version tag such as v0.9.22")
    try:
        with TemporaryFile() as archive:
            subprocess.run(["git", "archive", "--format=zip", args.revision], stdout=archive, check=True)
            with ZipFile(archive) as source:
                validate(source, args.tag)
    except (KeyError, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
