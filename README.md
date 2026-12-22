# A Collection of Being

Everything on the site comes from the `content` folder. Save a change there and the site rebuilds itself in a few minutes.

## Add things

| To add | Do this |
|---|---|
| Photos | Put them in a folder inside `content/photos`. New ones go to the front. A new folder becomes a new series. |
| A poem or essay | Use the form at app.pagescms.org, or add a file to `content/poetry` or `content/essays`. |
| An illustration or animation | Put it in `content/animations` (MP4, MOV, GIF, PNG, JPG). |
| Something inside the brain | Homepage and settings, "Inside the brain". |
| A quote from the mouth | Homepage and settings, "Words from the mouth". Empty means your newest titles. |

Uploads through the browser can be up to 25 MB each. Big photos are shrunk for the site automatically.
Name a photo in words (`red door on 5th.jpg`) and the name becomes its description for people using screen readers.

## Good to know

- This repository is public, so anyone can see and download what you upload, including full-size files, any location saved inside a photo, and older versions.
- If a file cannot be read, the site skips it and still publishes. The Actions tab shows a warning.
- The first run copies all writing, the About page and the photographs from collectedbeing.wordpress.com. It never overwrites anything you have edited. To check for newer posts there: Actions, Publish site, Run workflow, tick the box.

## The face

The drawing lives in `template/face`, one transparent picture per moving part. To touch up a part, replace its file with one of the same name and size. Moving or reshaping a part also means changing its position in `template/index.html`.

## See it on your own computer

    pip install -r tools/requirements.txt     # ffmpeg is needed too, for animations
    python tools/build.py                     # then open _site/index.html
