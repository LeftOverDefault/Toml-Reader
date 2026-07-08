def load(fp) -> dict:
    data = fp.read()
    return loads(data)


def loads(data: str) -> dict:
    parser = __Parser(data)
    return parser.parse()


class __Parser:
    def __init__(self, text: str) -> None:
        self.text: str = text
        self.pos: int = 0
        self.line: int = 1
        self.column: int = 1

        self.root: dict = {}
        self.current_table: dict = self.root


    def parse(self):
        while not self.__eof():
            self.__skip_whitespace_and_newlines()

            if self.__eof():
                break

            self.__parse_statement()

        return self.root


    #region Character Helpers

    def __peek(self, offset: int = 0) -> str:
        pos = self.pos + offset

        if pos >= len(self.text):
            return None

        return self.text[pos]


    def __advance(self) -> str | None:
        if self.__eof():
            return None

        ch = self.text[self.pos]
        self.pos += 1

        if ch == "\n":
            self.line += 1
            self.column = 1
        else:
            self.column += 1

        return ch


    def __match(self, string: str) -> bool:
        if self.text.startswith(string, self.pos):
            for _ in string:
                self.__advance()
            return True

        return False


    def __expect(self, char: str) -> str:
        actual = self.__peek()

        if actual != char:
            self.__error(f"Expected {char!r}, got {actual!r}")

        self.__advance()


    def __eof(self) -> bool:
        return self.pos >= len(self.text)


    def __error(self, message):
        raise ValueError(
            f"Line {self.line}, Column {self.column}: {message}"
        )


    #endregion


    #region Whitespace

    def __skip_spaces(self) -> None:
        while True:
            ch = self.__peek()

            if ch in (" ", "\t"):
                self.__advance()
            else:
                break


    def __skip_newlines(self) -> None:
        while True:
            if self.__match("\r\n"):
                continue

            if self.__peek() in ("\n", "\r"):
                self.__advance()
                continue

            break


    def __skip_comment(self) -> None:
        if self.__peek() != "#":
            return

        while not self.__eof():
            ch = self.__peek()

            if ch in ("\n", "\r"):
                break

            self.__advance()


    def __skip_whitespace_and_newlines(self) -> None:
        while True:
            start = self.pos

            self.__skip_spaces()

            if self.__peek() == "#":
                self.__skip_comment()

            self.__skip_newlines()

            if self.pos == start:
                break


    #endregion


    #region Top Level

    def __parse_statement(self) -> None:
        ch = self.__peek()

        if ch == "[":
            if self.__peek(1) == "[":
                self.__parse_array_table()
            else:
                self.__parse_table()
        else:
            self.__parse_key_value()


    def __parse_key_value(self) -> None:
        path = self.__parse_key()

        self.__skip_spaces()
        self.__expect("=")
        self.__skip_spaces()

        value = self.__parse_value()

        self.__assign(path, value)

        self.__skip_spaces()

        if self.__peek() == "#":
            self.__skip_comment()

        self.__skip_newlines()


    def __parse_table(self) -> None:
        self.__expect("[")

        self.__skip_spaces()
        path = self.__parse_key()
        self.__skip_spaces()

        self.__expect("]")

        self.current_table = self.__get_or_create_table(path)

        self.__skip_spaces()

        if self.__peek() == "#":
            self.__skip_comment()

        self.__skip_newlines()


    def __parse_array_table(self) -> None:
        self.__expect("[")
        self.__expect("[")

        self.__skip_spaces()
        path = self.__parse_key()
        self.__skip_spaces()

        self.__expect("]")
        self.__expect("]")

        self.current_table = self.__get_or_create_array_table(path)

        self.__skip_spaces()

        if self.__peek() == "#":
            self.__skip_comment()

        self.__skip_newlines()


    #endregion


    #region Keys

    def __parse_key(self) -> None:
        path = []

        while True:
            self.__skip_spaces()

            ch = self.__peek()

            if ch == '"':
                part = self.__parse_basic_string()

            elif ch == "'":
                part = self.__parse_literal_string()

            else:
                part = self.__parse_bare_key()

            path.append(part)

            self.__skip_spaces()

            if self.__peek() != ".":
                break

            self.__advance()

        return path


    def __parse_bare_key(self) -> None:
        start = self.pos

        while True:
            ch = self.__peek()

            if ch is None:
                break

            if ch.isalnum() or ch in "_-":
                self.__advance()
                continue

            break

        if self.pos == start:
            self.__error("Expected key")

        return self.text[start:self.pos]


    def __parse_quoted_key(self) -> None:
        if self.__peek() == '"':
            return self.__parse_basic_string()

        if self.__peek() == "'":
            return self.__parse_literal_string()

        self.__error("Expected quoted key")


    def __assign(self, path, value) -> None:
        table = self.current_table

        for part in path[:-1]:

            if part not in table:
                table[part] = {}

            elif not isinstance(table[part], dict):
                self.__error(f'"{part}" is not a table')

            table = table[part]

        key = path[-1]

        if key in table:
            self.__error(f'Duplicate key "{key}"')

        table[key] = value


    #endregion


    #region Values

    def __parse_value(self) -> None:
        ch = self.__peek()

        if ch is None:
            self.__error("Expected value")

        if self.__match('"""'):
            return self.__parse_multiline_basic_string()

        if self.__match("'''"):
            return self.__parse_multiline_literal_string()

        if ch == '"':
            return self.__parse_basic_string()

        if ch == "'":
            return self.__parse_literal_string()

        if ch == "[":
            return self.__parse_array()

        if ch == "{":
            return self.__parse_inline_table()

        if self.text.startswith("true", self.pos):
            self.pos += 4
            self.column += 4
            return True

        if self.text.startswith("false", self.pos):
            self.pos += 5
            self.column += 5
            return False

        return self.__parse_number_or_datetime()


    def __parse_basic_string(self) -> None:
        self.__expect('"')

        result = []

        while True:

            if self.__eof():
                self.__error("Unterminated string")

            ch = self.__advance()

            if ch == '"':
                break

            if ch == "\\":
                result.append(self.__parse_escape())
                continue

            result.append(ch)

        return "".join(result)


    def __parse_multiline_basic_string(self) -> None:
        result = []

        if self.__peek() == "\n":
            self.__advance()

        while True:
            if self.__eof():
                self.__error("Unterminated multiline string")

            if self.__match('"""'):
                break

            ch = self.__advance()

            if ch == "\\":
                result.append(self.__parse_escape(multiline=True))
                continue

            result.append(ch)

        return "".join(result)


    def __parse_literal_string(self) -> None:
        self.__expect("'")

        result = []

        while True:

            if self.__eof():
                self.__error("Unterminated string")

            ch = self.__advance()

            if ch == "'":
                break

            result.append(ch)

        return "".join(result)


    def __parse_multiline_literal_string(self) -> None:
        result = []

        if self.__peek() == "\n":
            self.__advance()

        while True:

            if self.__eof():
                self.__error("Unterminated multiline string")

            if self.__match("'''"):
                break

            result.append(self.__advance())

        return "".join(result)


    def __parse_number_or_datetime(self) -> None:
        start = self.pos

        while True:
            ch = self.__peek()

            if ch is None:
                break

            if ch in " \t\r\n,]}#":
                break

            self.__advance()

        token = self.text[start:self.pos]

        return self.__parse_atom(token)


    def __parse_atom(self, token):
        if self.__looks_like_datetime(token):
            return self.__parse_datetime(token)

        if self.__looks_like_float(token):
            return self.__parse_float(token)

        return self.__parse_integer(token)


    def __parse_escape(self, multiline = False) -> None:
        if self.__eof():
            self.__error("Incomplete escape sequence")

        ch = self.__advance()

        escapes = {
            "b": "\b",
            "t": "\t",
            "n": "\n",
            "f": "\f",
            "r": "\r",
            '"': '"',
            "\\": "\\",
        }

        if ch in escapes:
            return escapes[ch]

        if ch == "u":
            digits = "".join(self.__advance() for _ in range(4))
            return chr(int(digits, 16))

        if ch == "U":
            digits = "".join(self.__advance() for _ in range(8))
            return chr(int(digits, 16))

        # Line continuation in multiline strings
        if multiline and ch in ("\n", "\r"):
            self.__skip_spaces()
            return ""

        self.__error(f"Unknown escape sequence '\\{ch}'")


    def __parse_array(self) -> None:
        self.__expect("[")

        result = []

        self.__skip_spaces()

        if self.__peek() == "]":
            self.__advance()
            return result

        while True:
            self.__skip_spaces()

            result.append(self.__parse_value())

            self.__skip_spaces()

            ch = self.__peek()

            if ch == ",":
                self.__advance()
                continue

            if ch == "]":
                self.__advance()
                break

            self.__error("Expected ',' or ']'")

        return result


    def __parse_inline_table(self) -> None:
        self.__expect("{")

        table = {}

        self.__skip_spaces()

        if self.__peek() == "}":
            self.__advance()
            return table

        while True:

            path = self.__parse_key()

            self.__skip_spaces()
            self.__expect("=")
            self.__skip_spaces()

            value = self.__parse_value()

            current = table

            for part in path[:-1]:
                current = current.setdefault(part, {})

            current[path[-1]] = value

            self.__skip_spaces()

            ch = self.__peek()

            if ch == ",":
                self.__advance()
                self.__skip_spaces()
                continue

            if ch == "}":
                self.__advance()
                break

            self.__error("Expected ',' or '}'")

        return table


    def __parse_integer(self, token) -> None:
        token = token.replace("_", "")
        return int(token, 0)


    def __parse_float(self, token) -> None:
        token = token.replace("_", "")
        return float(token)


    def __parse_datetime(self, token) -> None:
        token = token.replace("Z", "+00:00")

        from datetime import datetime, date, time

        for parser in (
            datetime.fromisoformat,
            date.fromisoformat,
            time.fromisoformat,
        ):
            try:
                return parser(token)
            except ValueError:
                pass

        self.__error(f"Invalid date/time: {token}")


    def __looks_like_float(self, token) -> None:
        specials = {
            "inf",
            "+inf",
            "-inf",
            "nan",
            "+nan",
            "-nan",
        }

        if token.lower() in specials:
            return True

        return "." in token or "e" in token.lower()


    def __looks_like_datetime(self, token) -> None:
        return (
            "-" in token
            and any(c.isdigit() for c in token)
            and (
                "T" in token
                or ":" in token
            )
        )


    def __get_or_create_table(self, path):
        table = self.root

        for part in path:

            if part not in table:
                table[part] = {}

            elif not isinstance(table[part], dict):
                self.__error(f'"{part}" is not a table')

            table = table[part]

        return table


    def __get_or_create_array_table(self, path):
        table = self.root

        for part in path[:-1]:

            if part not in table:
                table[part] = {}

            table = table[part]

        name = path[-1]

        if name not in table:
            table[name] = []

        if not isinstance(table[name], list):
            self.__error(f'"{name}" is not an array of tables')

        new_table = {}
        table[name].append(new_table)

        return new_table


    #endregion


    #region Validation
    #endregion
