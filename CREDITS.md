# Credits — assets used in this build

All images are checked into `app/static/img/` and served locally. No hotlinks.
All photos come from Wikimedia Commons under the licence named for each file.

## Photos

| File | Source (Commons file) | Author | Licence |
|---|---|---|---|
| `hero-training.webp` | [Alpha speaking at GOGIS capacity building training.jpg](https://commons.wikimedia.org/wiki/File:Alpha_speaking_at_GOGIS_capacity_building_training.jpg) | See file page (CC0 release) | CC0 1.0 |
| `course-it.webp` | [AI Lab 1.jpg](https://commons.wikimedia.org/wiki/File:AI_Lab_1.jpg) | See file page (CC0 release) | CC0 1.0 |
| `course-language.webp` | [20230709 English classroom in school.jpg](https://commons.wikimedia.org/wiki/File:20230709_English_classroom_in_school.jpg) | See file page (CC0 release) | CC0 1.0 |
| `course-design.webp` | [20190126-asian-civilisation-museum-01.jpg](https://commons.wikimedia.org/wiki/File:20190126-asian-civilisation-museum-01.jpg) | Teohyc (Commons) | CC BY-SA 4.0 |
| `course-marketing.webp` | [Ashs-media-suite.jpg](https://commons.wikimedia.org/wiki/File:Ashs-media-suite.jpg) | Mosborne01 (Commons) | CC BY-SA 3.0 |
| `course-management.webp` | [A classroom in the Faculty of Architecture, FUASK.jpg](https://commons.wikimedia.org/wiki/File:A_classroom_in_the_Faculty_of_Architecture,_FUASK.jpg) | Kambai Akau (Commons) | CC BY-SA 4.0 |

Attribution for the CC BY-SA files: the images were cropped to 1200×675 for this demo, and ShareAlike applies to
the adapted images themselves. This build is now published as a public demo, so the attribution is kept visible
in two places: this file, and the in-app page `/credits` (المصادر والتراخيص), which every visitor can open and
which links the licence and the source page for each file. Do not remove either while these images are in use.

## Font

**IBM Plex Sans Arabic** (Regular, Medium, SemiBold, Bold) — © IBM, licensed under the
[SIL Open Font License 1.1](https://github.com/IBM/plex/blob/master/LICENSE.txt). Files live in
`app/static/fonts/` and are served locally.

## Icons

The logo mark, favicon and the small marks in the UI are inline SVG drawn for this project. No icon font,
no third-party icon set.

## Data

All names, phone numbers, emails, course names and the tenant name ("مركز تدريب") are invented for the
review build. Phone numbers use the unallocated 019 prefix with an all-zero block (01900000001…), emails use `example.com`, and lecture
links use `meet.example.com`.

## Font licence — the answer in writing

The four IBM Plex Sans Arabic files are redistributed **with the licence text in the repository**:
`app/static/fonts/OFL.txt` (SIL Open Font License 1.1, including the copyright line
"Copyright © 2017 IBM Corp. with Reserved Font Name \"Plex\"") and `app/static/fonts/NOTICE.txt`
(source, files, and the two clauses quoted below).

The OFL requires it. Condition 2 says original or modified versions "may be bundled, redistributed
and/or sold with any software, **provided that each copy contains the above copyright notice and this
license**", and allows those to be "stand-alone text files". Condition 5 requires that the font
"must be distributed entirely under this license".

What that means here: the `.ttf` files never travel alone — the repo carries OFL.txt beside them, and
NOTICE.txt names the files it covers. If the fonts are ever copied into another project, copy both
text files with them. The font is not sold by itself, not renamed, and not modified.
