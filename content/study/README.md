# Study files

One file per chapter, `NN.txt`, both languages in the same line: `English ~ Tiếng Việt`. No `~` means the text is the same in both.

```
@sketch One sentence that holds the whole topic ~ Một câu chứa cả chủ đề
user:Click / a short note ~ Bấm / ghi chú ngắn ->(label ~ nhãn) bolt:Redis {y} -> db:Database {b}
@story
An example from daily life ~ Một ví dụ đời thường
@say
Cue ~ Gợi ý :: The sentence to say, ==with the key words== ~ Câu để nói, ==có từ khoá==
@hook
The line that brings everything back ~ Câu gợi lại tất cả
@trap
What not to say ~ Điều không nên nói
@keys
10.1 One line for section 10.1 ~ Một dòng cho mục 10.1
```

The build stops if a part is missing, if an icon does not exist, or if `@keys` does not have exactly one line for every numbered section.

## Lines inside `@sketch`

| Line | Draws |
|---|---|
| `icon:Title / note {y}` | A box. `y` yellow = remember, `r` red = danger, `n` no box. `b`, `g`, `p` are plain ink in boxes and grey in strips and bars |
| `a -> b`, `a <- b`, `a <-> b`, `a x> b` | Arrows; `x>` is a broken one. `->(text)` puts text on the arrow |
| `icon:A + icon:B`, `icon:A = icon:B` | Boxes side by side. `+` and `=` need spaces and an icon after them |
| `v text` | An arrow down |
| `[ Title {b}` … `]` | A frame around the lines between |
| `cols` … `end` | Frames or boxes next to each other, under each other on a phone |
| `cells: name \| a {g} \| b` | A strip of cells. Strips in a row share their columns |
| `bars: name=40 (note) {g} \| …` | Bars, in percent of the width |
| `lanes: icon:A \| icon:B`, then `1>2 text`, `2x1 text`, `@1 text`, `@1-2 text {r}` | Who sends what to whom, over time |
| `loop text` | "… and again" |
| `note text` | A sentence marked yellow |

Icon names are in `ICONS` in `sketch.py`. Keep a label short and never use `)` followed by a space inside it. Five or more boxes in a row are drawn smaller.
