# Gondor PvP

This addon targets WoW Forever interface 16001. Preserve the original artwork and milestone CSV. Follow the scoped guides in Core/AGENTS.md, Alerts/AGENTS.md, Cards/AGENTS.md, KillShare/AGENTS.md, Points/AGENTS.md, Interface/AGENTS.md, and Development/AGENTS.md for their corresponding modules. Run the offline tests after changes. Live-client behavior remains unverified; never claim the addon has been tested in Forever without evidence. Player-controlled Lua and saved data cannot provide tamper-proof rewards.

## Release to CurseForge

Use Git and GitHub CLI for releases. GitHub repo `GM-King/Gondor_pvp` sends push events to CurseForge project **1819763** through native webhook **715736485**. The project packages tagged commits only. A push to `main` runs CI, and a subsequent version-tag push starts packaging. The root `.pkgmeta` controls the archive contents. CurseForge substitutes the tag for `@project-version@` in `Gondor_PvP.toc`. Keep the local version block and WoW Forever interface `16001` intact unless the client target changes.

1. **Prepare the release commit.** Fetch the remote refs, check existing tags, and choose the next unused version tag. Use an unsuffixed tag such as `v0.9.22` for the Release channel that players receive by default. Replace the contents of `CHANGELOG.txt` with a heading of `Gondor PvP <tag>` and bullets describing this update for players. Git preserves earlier notes. CurseForge reads this file through the root `.pkgmeta` manual-changelog setting. Run the offline tests and complete any guild testing requested for the update. Stage only the intended changes and commit them. Keep `.env` and the CurseForge API token out of Git, command output, and release notes.
2. **Validate the exact commit.** In PowerShell, set `$tag` to the selected release version and `$commit` to the full SHA of the release commit. Validate its package contents, push the commit to `main` through the normal repository workflow, and find the package check for that exact SHA.

   ```powershell
   $repo = 'GM-King/Gondor_pvp'
   $tag = 'vMAJOR.MINOR.PATCH'
   $commit = git rev-parse HEAD
   python -B -m unittest discover -s tests
   python -B Development/check_package.py --revision $commit --tag $tag
   git push origin main
   $runId = gh run list --repo $repo --workflow package.yml --branch main --event push --commit $commit --limit 1 --json databaseId --jq '.[0].databaseId'
   gh run watch $runId --repo $repo --exit-status
   ```

   Run these commands in order and stop at any failed check. If GitHub has yet to list the run, repeat the lookup before starting `gh run watch`. If the update lands via a pull request, use the resulting commit on `main` for package validation and the CI check. If `gh` can access the repository but Git cannot authenticate, configure Git to use the signed-in CLI account with `gh auth setup-git`.

3. **Push the release tag after CI passes.** Create an annotated tag on the exact commit checked by CI. Push only that tag. Leave existing release tags in place.

   ```powershell
   git tag -a $tag $commit -m "Gondor PvP $tag"
   git push origin "refs/tags/${tag}:refs/tags/${tag}"
   ```

4. **Verify delivery and publication.** Resolve the remote tag and confirm it points to `$commit`. Inspect the webhook delivery for `refs/tags/$tag`. Filter GitHub CLI output to the relevant fields so it does not print the webhook URL or credentials.

   ```powershell
   $tagObject = gh api "repos/$repo/git/ref/tags/$tag" --jq '.object.sha'
   gh api "repos/$repo/git/tags/$tagObject" --jq '{tag,commit:.object.sha}'
   $hook = "repos/$repo/hooks/715736485/deliveries"
   (gh api "${hook}?per_page=20" | ConvertFrom-Json) | Where-Object event -eq push | Select-Object id,status_code,delivered_at
   gh api "$hook/<delivery-id>" --jq '{ref:.request.payload.ref,status_code}'
   ```

   A 2xx response for the exact tag confirms delivery. Open the new file on CurseForge and confirm its version, Release type, Forever compatibility, and player-facing changelog. Download its ZIP and compare the shipped gameplay Lua with the tagged source before reporting the build as verified. If delivery fails, inspect the webhook settings and the failed delivery in GitHub, fix the cause, then redeliver the failed event. If delivery succeeded and no file appears, check CurseForge packaging or moderation status before retrying.

[CurseForge packaging guide](https://support.curseforge.com/support/solutions/articles/9000197281-automatic-packaging) · [Gondor PvP files on CurseForge](https://www.curseforge.com/wow/addons/gondor-pvp/files)
