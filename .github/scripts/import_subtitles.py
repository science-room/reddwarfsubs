import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TABLE = "subtitles_new"
FRAME_MS = 40
ROWS_PER_INSERT = 300
DEFAULT_OUTPUT = ROOT / "build" / "subtitles_new.sql"

CREATE_TABLE = f"""CREATE TABLE `{TABLE}` (
  `id` int(11) NOT NULL,
  `episode` int(11) NOT NULL,
  `line_1` varchar(255) CHARACTER SET utf8mb3 COLLATE utf8mb3_bin NOT NULL,
  `line_2` varchar(255) CHARACTER SET utf8mb3 COLLATE utf8mb3_bin NOT NULL,
  `search_lines` text CHARACTER SET utf8mb3 COLLATE utf8mb3_general_ci NOT NULL,
  `ts_in` float NOT NULL,
  `ts_out` float NOT NULL,
  `line_1_character` int(11) DEFAULT NULL,
  `line_2_character` int(11) DEFAULT NULL
) ENGINE=MyISAM DEFAULT CHARSET=latin1 COLLATE=latin1_swedish_ci;

ALTER TABLE `{TABLE}`
  ADD PRIMARY KEY (`id`),
  ADD KEY `line1` (`line_1`),
  ADD KEY `line2` (`line_2`),
  ADD KEY `episodets` (`episode`,`ts_in`,`ts_out`);
ALTER TABLE `{TABLE}` ADD FULLTEXT KEY `search_lines` (`search_lines`);
ALTER TABLE `{TABLE}` ADD FULLTEXT KEY `ft_search_lines` (`search_lines`);
ALTER TABLE `{TABLE}`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT, AUTO_INCREMENT={{next_id}};
"""

ESCAPES = {
    "\\": "\\\\",
    "'": "\\'",
    '"': '\\"',
    "\0": "\\0",
    "\n": "\\n",
    "\r": "\\r",
    "\x1a": "\\Z",
}


def srt_time_to_ms(value):
    hms, millis = value.strip().split(",")
    hours, minutes, seconds = (int(part) for part in hms.split(":"))
    return ((hours * 60 + minutes) * 60 + seconds) * 1000 + int(millis)


def ms_to_frames(ms):
    return (ms + FRAME_MS // 2) // FRAME_MS


def search_lines(line_1, line_2):
    return re.sub(r"[^A-Za-z0-9 ]", "", f"{line_1} {line_2}")


def read_episodes():
    files = sorted(ROOT.glob("*/*.srt"), key=str)
    rows = []
    for episode, path in enumerate(files, start=1):
        text = path.read_text(encoding="utf-8-sig").replace("\r\n", "\n").strip()
        for block in re.split(r"\n\s*\n", text):
            lines = block.split("\n")
            start, end = (part.strip() for part in lines[1].split("-->"))
            texts = lines[2:]
            line_1 = texts[0] if texts else ""
            line_2 = texts[1] if len(texts) > 1 else ""
            rows.append((
                episode,
                line_1,
                line_2,
                search_lines(line_1, line_2),
                ms_to_frames(srt_time_to_ms(start)),
                ms_to_frames(srt_time_to_ms(end)),
            ))
    return files, rows


def sql_string(value):
    return "'" + "".join(ESCAPES.get(char, char) for char in value) + "'"


def sql_row(row):
    episode, line_1, line_2, search, ts_in, ts_out = row
    return (
        f"({episode}, {sql_string(line_1)}, {sql_string(line_2)}, {sql_string(search)}, "
        f"{ts_in}, {ts_out}, NULL, NULL)"
    )


def write_sql(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as out:
        out.write("-- Rebuilds subtitles_new from the SRT files in this repository.\n")
        out.write("-- Running this file drops and recreates the table, then inserts every subtitle line.\n\n")
        out.write("SET SQL_MODE = \"NO_AUTO_VALUE_ON_ZERO\";\n")
        out.write("START TRANSACTION;\n")
        out.write("SET time_zone = \"+00:00\";\n\n")
        out.write("/*!40101 SET @OLD_CHARACTER_SET_CLIENT=@@CHARACTER_SET_CLIENT */;\n")
        out.write("/*!40101 SET @OLD_CHARACTER_SET_RESULTS=@@CHARACTER_SET_RESULTS */;\n")
        out.write("/*!40101 SET @OLD_COLLATION_CONNECTION=@@COLLATION_CONNECTION */;\n")
        out.write("/*!40101 SET NAMES utf8mb4 */;\n\n")
        out.write(f"DROP TABLE IF EXISTS `{TABLE}`;\n")
        out.write(CREATE_TABLE.format(next_id=len(rows) + 1))
        out.write("\n")
        for start in range(0, len(rows), ROWS_PER_INSERT):
            batch = rows[start:start + ROWS_PER_INSERT]
            values = ",\n".join(sql_row(row) for row in batch)
            out.write(
                f"INSERT INTO `{TABLE}` (`episode`, `line_1`, `line_2`, `search_lines`, "
                f"`ts_in`, `ts_out`, `line_1_character`, `line_2_character`) VALUES\n{values};\n"
            )
        out.write("COMMIT;\n\n")
        out.write("/*!40101 SET CHARACTER_SET_CLIENT=@OLD_CHARACTER_SET_CLIENT */;\n")
        out.write("/*!40101 SET CHARACTER_SET_RESULTS=@OLD_CHARACTER_SET_RESULTS */;\n")
        out.write("/*!40101 SET COLLATION_CONNECTION=@OLD_COLLATION_CONNECTION */;\n")


def main():
    output = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_OUTPUT
    files, rows = read_episodes()
    write_sql(output, rows)
    print(f"Read {len(files)} SRT files, {len(rows)} subtitle lines")
    print(f"Wrote {output}")


if __name__ == "__main__":
    main()
