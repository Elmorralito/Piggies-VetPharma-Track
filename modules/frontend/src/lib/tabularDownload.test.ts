import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { csvEscape, toCsv, toSpreadsheetMl } from "./tabularDownload.ts";

describe("tabularDownload", () => {
  it("escapes CSV cells that need quoting", () => {
    assert.equal(csvEscape("plain"), "plain");
    assert.equal(csvEscape('say "hi"'), '"say ""hi"""');
    assert.equal(csvEscape("a,b"), '"a,b"');
    assert.equal(csvEscape("line\nbreak"), '"line\nbreak"');
    assert.equal(csvEscape(12.5), "12.5");
    assert.equal(csvEscape(null), "");
  });

  it("joins CSV rows with CRLF", () => {
    assert.equal(toCsv([["Code", "Amt"], ["A1", 10], ['x,y', null]]), 'Code,Amt\r\nA1,10\r\n"x,y",');
  });

  it("emits SpreadsheetML with typed number cells", () => {
    const xml = toSpreadsheetMl({
      name: "Purchases",
      rows: [
        ["Code", "Jan"],
        ["A1", 42],
      ],
    });
    assert.match(xml, /ss:Name="Purchases"/);
    assert.match(xml, /ss:Type="String">Code</);
    assert.match(xml, /ss:Type="Number">42</);
  });

  it("neutralizes spreadsheet formula triggers in string cells", () => {
    assert.equal(csvEscape("=1+1"), "'=1+1");
    assert.equal(csvEscape("+cmd|x"), "'+cmd|x");
    assert.equal(csvEscape("-2+3"), "'-2+3");
    assert.equal(csvEscape("@SUM(A1)"), "'@SUM(A1)");
    assert.equal(csvEscape("\t=1+1"), "'\t=1+1");
    assert.equal(csvEscape("\n=1+1"), '"\'\n=1+1"');
    assert.equal(csvEscape(" \t=1+1"), "' \t=1+1");
    assert.equal(csvEscape("  =1+1"), "'  =1+1");
    assert.equal(csvEscape(-12.5), "-12.5");
    assert.equal(csvEscape("-12.5"), "-12.5");

    const xml = toSpreadsheetMl({
      name: "Safe",
      rows: [["=HYPERLINK()", -5]],
    });
    assert.match(xml, /ss:Type="String">'=HYPERLINK\(\)</);
    assert.match(xml, /ss:Type="Number">-5</);
  });
});
