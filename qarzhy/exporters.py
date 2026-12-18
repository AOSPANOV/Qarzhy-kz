from __future__ import annotations

import csv
import io
import zipfile
from abc import ABC, abstractmethod
from collections.abc import Sequence
from decimal import Decimal
from xml.etree import ElementTree as ET


class CsvExporter(ABC):
    @abstractmethod
    def export(self, headers: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
        raise NotImplementedError


class BasicCsvExporter(CsvExporter):
    def export(self, headers: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
        stream = io.StringIO(newline="")
        writer = csv.writer(stream)
        writer.writerow(headers)
        writer.writerows(rows)
        return stream.getvalue()


class CsvExporterDecorator(CsvExporter):
    def __init__(self, wrapped: CsvExporter) -> None:
        self._wrapped = wrapped


class SafeCsvExporter(CsvExporterDecorator):
    """Adds spreadsheet-safe text handling and Excel-friendly UTF-8 BOM."""

    def export(self, headers: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
        safe_headers = [self._safe_cell(value) for value in headers]
        safe_rows = [
            [self._safe_cell(value) for value in row]
            for row in rows
        ]
        return "\ufeff" + self._wrapped.export(safe_headers, safe_rows)

    @staticmethod
    def _safe_cell(value: str) -> str:
        if value.lstrip(" \t\r\n").startswith(("=", "+", "-", "@")):
            return "'" + value
        return value


class XlsxExporter:
    """Builds a small styled Excel workbook using only the Python standard library."""

    _MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    _REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    _PACKAGE_REL = "http://schemas.openxmlformats.org/package/2006/relationships"
    _CONTENT_TYPES = "http://schemas.openxmlformats.org/package/2006/content-types"

    def export(
        self,
        summary_labels: Sequence[str],
        summary_values: Sequence[str | int],
        transaction_headers: Sequence[str],
        transactions: Sequence[Sequence[str | int | Decimal]],
        summary_title: str,
        transactions_title: str,
        subtitle: str,
        plan_fact_headers: Sequence[str] | None = None,
        plan_fact_rows: Sequence[Sequence[str | int]] = (),
        plan_fact_title: str = "Plan vs. actual",
    ) -> bytes:
        if len(summary_labels) != len(summary_values) + 2:
            raise ValueError(
                "Provide two summary headers and one label for each summary value."
            )
        if len(transaction_headers) not in {5, 6, 9}:
            raise ValueError("Transaction exports must contain five, six, or nine columns.")
        if any(len(row) != len(transaction_headers) for row in transactions):
            raise ValueError("Every transaction row must match the header width.")
        if plan_fact_headers is not None:
            if len(plan_fact_headers) != 6:
                raise ValueError("Plan-fact exports must contain exactly six columns.")
            if any(len(row) != len(plan_fact_headers) for row in plan_fact_rows):
                raise ValueError("Every plan-fact row must match the header width.")
        include_plan_fact = plan_fact_headers is not None

        ET.register_namespace("", self._MAIN)
        ET.register_namespace("r", self._REL)
        workbook = self._workbook_xml(include_plan_fact)
        workbook_relationships = self._workbook_relationships_xml(include_plan_fact)
        styles = self._styles_xml()
        summary_sheet = self._summary_sheet(
            summary_labels, summary_values, summary_title, subtitle
        )
        transactions_sheet = self._transactions_sheet(
            transaction_headers, transactions, transactions_title, subtitle
        )
        plan_fact_sheet = (
            self._plan_fact_sheet(
                plan_fact_headers,
                plan_fact_rows,
                plan_fact_title,
                subtitle,
            )
            if plan_fact_headers is not None
            else None
        )

        output = io.BytesIO()
        with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(
                "[Content_Types].xml",
                self._content_types_xml(include_plan_fact),
            )
            archive.writestr("_rels/.rels", self._root_relationships_xml())
            archive.writestr("xl/workbook.xml", workbook)
            archive.writestr("xl/_rels/workbook.xml.rels", workbook_relationships)
            archive.writestr("xl/styles.xml", styles)
            archive.writestr("xl/worksheets/sheet1.xml", summary_sheet)
            archive.writestr("xl/worksheets/sheet2.xml", transactions_sheet)
            if plan_fact_sheet is not None:
                archive.writestr("xl/worksheets/sheet3.xml", plan_fact_sheet)
        return output.getvalue()

    @classmethod
    def _tag(cls, name: str) -> str:
        return f"{{{cls._MAIN}}}{name}"

    @staticmethod
    def _xml(element: ET.Element) -> bytes:
        return ET.tostring(element, encoding="utf-8", xml_declaration=True)

    @classmethod
    def _workbook_xml(cls, include_plan_fact: bool = False) -> bytes:
        root = ET.Element(cls._tag("workbook"))
        sheets = ET.SubElement(root, cls._tag("sheets"))
        ET.SubElement(
            sheets,
            cls._tag("sheet"),
            {"name": "Summary", "sheetId": "1", f"{{{cls._REL}}}id": "rId1"},
        )
        ET.SubElement(
            sheets,
            cls._tag("sheet"),
            {
                "name": "Transactions",
                "sheetId": "2",
                f"{{{cls._REL}}}id": "rId2",
            },
        )
        if include_plan_fact:
            ET.SubElement(
                sheets,
                cls._tag("sheet"),
                {
                    "name": "Plan-Fact",
                    "sheetId": "3",
                    f"{{{cls._REL}}}id": "rId4",
                },
            )
        return cls._xml(root)

    @classmethod
    def _workbook_relationships_xml(cls, include_plan_fact: bool = False) -> bytes:
        root = ET.Element(f"{{{cls._PACKAGE_REL}}}Relationships")
        for relation_id, target in (
            ("rId1", "worksheets/sheet1.xml"),
            ("rId2", "worksheets/sheet2.xml"),
            ("rId3", "styles.xml"),
        ):
            ET.SubElement(
                root,
                f"{{{cls._PACKAGE_REL}}}Relationship",
                {
                    "Id": relation_id,
                    "Type": (
                        f"{cls._REL}/"
                        + ("styles" if target == "styles.xml" else "worksheet")
                    ),
                    "Target": target,
                },
            )
        if include_plan_fact:
            ET.SubElement(
                root,
                f"{{{cls._PACKAGE_REL}}}Relationship",
                {
                    "Id": "rId4",
                    "Type": f"{cls._REL}/worksheet",
                    "Target": "worksheets/sheet3.xml",
                },
            )
        return cls._xml(root)

    @classmethod
    def _root_relationships_xml(cls) -> bytes:
        root = ET.Element(f"{{{cls._PACKAGE_REL}}}Relationships")
        ET.SubElement(
            root,
            f"{{{cls._PACKAGE_REL}}}Relationship",
            {
                "Id": "rId1",
                "Type": f"{cls._REL}/officeDocument",
                "Target": "xl/workbook.xml",
            },
        )
        return cls._xml(root)

    @classmethod
    def _content_types_xml(cls, include_plan_fact: bool = False) -> bytes:
        root = ET.Element(f"{{{cls._CONTENT_TYPES}}}Types")
        ET.SubElement(
            root,
            f"{{{cls._CONTENT_TYPES}}}Default",
            {"Extension": "rels", "ContentType": "application/vnd.openxmlformats-package.relationships+xml"},
        )
        ET.SubElement(
            root,
            f"{{{cls._CONTENT_TYPES}}}Default",
            {"Extension": "xml", "ContentType": "application/xml"},
        )
        sheet_overrides = [
            (
                "/xl/workbook.xml",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml",
            ),
            (
                "/xl/worksheets/sheet1.xml",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml",
            ),
            (
                "/xl/worksheets/sheet2.xml",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml",
            ),
        ]
        if include_plan_fact:
            sheet_overrides.append(
                (
                    "/xl/worksheets/sheet3.xml",
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml",
                )
            )
        for part, content_type in (
            *sheet_overrides,
            (
                "/xl/styles.xml",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml",
            ),
        ):
            ET.SubElement(
                root,
                f"{{{cls._CONTENT_TYPES}}}Override",
                {"PartName": part, "ContentType": content_type},
            )
        return cls._xml(root)

    @classmethod
    def _styles_xml(cls) -> bytes:
        root = ET.Element(cls._tag("styleSheet"))
        number_formats = ET.SubElement(root, cls._tag("numFmts"), {"count": "1"})
        ET.SubElement(
            number_formats,
            cls._tag("numFmt"),
            {"numFmtId": "164", "formatCode": '#,##0.00 "₸"'},
        )
        fonts = ET.SubElement(root, cls._tag("fonts"), {"count": "3"})
        for bold, size, color in (
            (False, "11", "FF17243A"),
            (True, "18", "FFFFFFFF"),
            (True, "11", "FFFFFFFF"),
        ):
            font = ET.SubElement(fonts, cls._tag("font"))
            if bold:
                ET.SubElement(font, cls._tag("b"))
            ET.SubElement(font, cls._tag("sz"), {"val": size})
            ET.SubElement(font, cls._tag("color"), {"rgb": color})
            ET.SubElement(font, cls._tag("name"), {"val": "Calibri"})
            ET.SubElement(font, cls._tag("family"), {"val": "2"})

        fills = ET.SubElement(root, cls._tag("fills"), {"count": "4"})
        ET.SubElement(fills, cls._tag("fill")).append(
            ET.Element(cls._tag("patternFill"), {"patternType": "none"})
        )
        ET.SubElement(fills, cls._tag("fill")).append(
            ET.Element(cls._tag("patternFill"), {"patternType": "gray125"})
        )
        for color in ("FF10233F", "FFEAF1FF"):
            fill = ET.SubElement(fills, cls._tag("fill"))
            ET.SubElement(
                fill,
                cls._tag("patternFill"),
                {"patternType": "solid"},
            )
            ET.SubElement(fill[-1], cls._tag("fgColor"), {"rgb": color})
            ET.SubElement(fill[-1], cls._tag("bgColor"), {"indexed": "64"})

        borders = ET.SubElement(root, cls._tag("borders"), {"count": "1"})
        border = ET.SubElement(borders, cls._tag("border"))
        for side in ("left", "right", "top", "bottom", "diagonal"):
            ET.SubElement(border, cls._tag(side))

        style_formats = ET.SubElement(root, cls._tag("cellStyleXfs"), {"count": "1"})
        ET.SubElement(style_formats, cls._tag("xf"), {"numFmtId": "0", "fontId": "0", "fillId": "0", "borderId": "0"})
        formats = ET.SubElement(root, cls._tag("cellXfs"), {"count": "6"})
        for attributes in (
            {"numFmtId": "0", "fontId": "0", "fillId": "0", "borderId": "0", "xfId": "0"},
            {"numFmtId": "0", "fontId": "1", "fillId": "2", "borderId": "0", "xfId": "0", "applyAlignment": "1"},
            {"numFmtId": "0", "fontId": "2", "fillId": "2", "borderId": "0", "xfId": "0", "applyAlignment": "1"},
            {"numFmtId": "164", "fontId": "0", "fillId": "0", "borderId": "0", "xfId": "0"},
            {"numFmtId": "0", "fontId": "0", "fillId": "3", "borderId": "0", "xfId": "0"},
            {"numFmtId": "164", "fontId": "0", "fillId": "3", "borderId": "0", "xfId": "0"},
        ):
            cell_format = ET.SubElement(formats, cls._tag("xf"), attributes)
            if attributes.get("applyAlignment"):
                ET.SubElement(
                    cell_format,
                    cls._tag("alignment"),
                    {"vertical": "center", "wrapText": "1"},
                )
        cell_styles = ET.SubElement(root, cls._tag("cellStyles"), {"count": "1"})
        ET.SubElement(
            cell_styles,
            cls._tag("cellStyle"),
            {"name": "Normal", "xfId": "0", "builtinId": "0"},
        )
        return cls._xml(root)

    @staticmethod
    def _column_name(index: int) -> str:
        result = ""
        while index:
            index, remainder = divmod(index - 1, 26)
            result = chr(65 + remainder) + result
        return result

    @classmethod
    def _cell(
        cls,
        row: ET.Element,
        reference: str,
        value: str | int | Decimal,
        style: int = 0,
    ) -> None:
        cell = ET.SubElement(
            row,
            cls._tag("c"),
            {"r": reference, **({"s": str(style)} if style else {})},
        )
        if isinstance(value, Decimal):
            ET.SubElement(cell, cls._tag("v")).text = format(value, "f")
        elif isinstance(value, int):
            ET.SubElement(cell, cls._tag("v")).text = (
                (
                    f"{'-' if value < 0 else ''}{abs(value) // 100}."
                    f"{abs(value) % 100:02d}"
                )
                if style in {3, 5}
                else str(value)
            )
        else:
            cell.set("t", "inlineStr")
            inline = ET.SubElement(cell, cls._tag("is"))
            text = ET.SubElement(inline, cls._tag("t"))
            if value != value.strip():
                text.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
            text.text = value

    @classmethod
    def _summary_sheet(
        cls,
        labels: Sequence[str],
        values: Sequence[str | int],
        title: str,
        subtitle: str,
    ) -> bytes:
        root = ET.Element(cls._tag("worksheet"))
        views = ET.SubElement(root, cls._tag("sheetViews"))
        ET.SubElement(views, cls._tag("sheetView"), {"workbookViewId": "0"})
        columns = ET.SubElement(root, cls._tag("cols"))
        for index, width in ((1, "30"), (2, "24")):
            ET.SubElement(columns, cls._tag("col"), {"min": str(index), "max": str(index), "width": width, "customWidth": "1"})
        data = ET.SubElement(root, cls._tag("sheetData"))
        row = ET.SubElement(data, cls._tag("row"), {"r": "1", "ht": "32", "customHeight": "1"})
        cls._cell(row, "A1", title, 1)
        row = ET.SubElement(data, cls._tag("row"), {"r": "2", "ht": "24", "customHeight": "1"})
        cls._cell(row, "A2", subtitle, 2)
        row = ET.SubElement(data, cls._tag("row"), {"r": "4"})
        cls._cell(row, "A4", labels[0], 2)
        cls._cell(row, "B4", labels[1], 2)
        for index, (label, value) in enumerate(zip(labels[2:], values), start=5):
            row = ET.SubElement(data, cls._tag("row"), {"r": str(index), "ht": "22"})
            emphasis = index == 8
            cls._cell(row, f"A{index}", label, 4 if emphasis else 0)
            style = 5 if emphasis and isinstance(value, int) else 3 if isinstance(value, int) and index in {6, 7, 8} else 0
            cls._cell(row, f"B{index}", value, style)
        merge_cells = ET.SubElement(root, cls._tag("mergeCells"), {"count": "1"})
        ET.SubElement(merge_cells, cls._tag("mergeCell"), {"ref": "A1:B1"})
        return cls._xml(root)

    @classmethod
    def _transactions_sheet(
        cls,
        headers: Sequence[str],
        transactions: Sequence[Sequence[str | int | Decimal]],
        title: str,
        subtitle: str,
    ) -> bytes:
        root = ET.Element(cls._tag("worksheet"))
        views = ET.SubElement(root, cls._tag("sheetViews"))
        view = ET.SubElement(views, cls._tag("sheetView"), {"workbookViewId": "0"})
        ET.SubElement(view, cls._tag("pane"), {"ySplit": "4", "topLeftCell": "A5", "activePane": "bottomLeft", "state": "frozen"})
        columns = ET.SubElement(root, cls._tag("cols"))
        widths = {
            5: ("14", "16", "20", "36", "18"),
            6: ("14", "16", "20", "20", "36", "18"),
            9: ("14", "16", "20", "20", "36", "18", "13", "16", "20"),
        }[len(headers)]
        for index, width in enumerate(widths, start=1):
            ET.SubElement(columns, cls._tag("col"), {"min": str(index), "max": str(index), "width": width, "customWidth": "1"})
        data = ET.SubElement(root, cls._tag("sheetData"))
        row = ET.SubElement(data, cls._tag("row"), {"r": "1", "ht": "32", "customHeight": "1"})
        cls._cell(row, "A1", title, 1)
        row = ET.SubElement(data, cls._tag("row"), {"r": "2", "ht": "24", "customHeight": "1"})
        cls._cell(row, "A2", subtitle, 2)
        header_row = ET.SubElement(data, cls._tag("row"), {"r": "4", "ht": "24", "customHeight": "1"})
        for column, header in enumerate(headers, start=1):
            cls._cell(header_row, f"{cls._column_name(column)}4", header, 2)
        for row_number, values in enumerate(transactions, start=5):
            row = ET.SubElement(data, cls._tag("row"), {"r": str(row_number)})
            for column, value in enumerate(values, start=1):
                style = 3 if column == len(headers) else 0
                cls._cell(row, f"{cls._column_name(column)}{row_number}", value, style)
        ET.SubElement(
            root,
            cls._tag("autoFilter"),
            {
                "ref": (
                    f"A4:{cls._column_name(len(headers))}"
                    f"{max(4, len(transactions) + 4)}"
                )
            },
        )
        return cls._xml(root)

    @classmethod
    def _plan_fact_sheet(
        cls,
        headers: Sequence[str],
        rows: Sequence[Sequence[str | int]],
        title: str,
        subtitle: str,
    ) -> bytes:
        root = ET.Element(cls._tag("worksheet"))
        views = ET.SubElement(root, cls._tag("sheetViews"))
        view = ET.SubElement(views, cls._tag("sheetView"), {"workbookViewId": "0"})
        ET.SubElement(
            view,
            cls._tag("pane"),
            {
                "ySplit": "4",
                "topLeftCell": "A5",
                "activePane": "bottomLeft",
                "state": "frozen",
            },
        )
        columns = ET.SubElement(root, cls._tag("cols"))
        for index, width in enumerate(("22", "22", "18", "18", "20", "18"), start=1):
            ET.SubElement(
                columns,
                cls._tag("col"),
                {
                    "min": str(index),
                    "max": str(index),
                    "width": width,
                    "customWidth": "1",
                },
            )
        data = ET.SubElement(root, cls._tag("sheetData"))
        row = ET.SubElement(
            data, cls._tag("row"), {"r": "1", "ht": "32", "customHeight": "1"}
        )
        cls._cell(row, "A1", title, 1)
        row = ET.SubElement(
            data, cls._tag("row"), {"r": "2", "ht": "24", "customHeight": "1"}
        )
        cls._cell(row, "A2", subtitle, 2)
        header_row = ET.SubElement(
            data, cls._tag("row"), {"r": "4", "ht": "24", "customHeight": "1"}
        )
        for column, header in enumerate(headers, start=1):
            cls._cell(header_row, f"{cls._column_name(column)}4", header, 2)
        for row_number, values in enumerate(rows, start=5):
            row = ET.SubElement(data, cls._tag("row"), {"r": str(row_number)})
            for column, value in enumerate(values, start=1):
                cls._cell(
                    row,
                    f"{cls._column_name(column)}{row_number}",
                    value,
                    3 if column >= 3 else 0,
                )
        ET.SubElement(
            root,
            cls._tag("autoFilter"),
            {"ref": f"A4:F{max(4, len(rows) + 4)}"},
        )
        return cls._xml(root)
