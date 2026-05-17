"""Excel Export - generates XLSX files."""
import io, zipfile, datetime
from xml.sax.saxutils import escape

def _cell(col, row, value, is_str=False):
    cl = chr(64 + col)
    if is_str:
        return f'<c r="{cl}{row}" t="str"><v>{escape(str(value))}</v></c>\n'
    return f'<c r="{cl}{row}"><v>{value}</v></c>\n'

def generate_excel(customers):
    buf = io.BytesIO()
    z = zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED)
    sc = 3 + len(customers)
    so = ''.join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>\n' for i in range(1, sc+1))
    z.writestr('[Content_Types].xml', f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">\n<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>\n<Default Extension="xml" ContentType="application/xml"/>\n<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>\n{so}<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>\n</Types>')
    z.writestr('_rels/.rels', '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>\n</Relationships>')
    rels = ''.join(f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>\n' for i in range(1, sc+1))
    rels += f'<Relationship Id="rId{sc+1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>\n'
    z.writestr('xl/_rels/workbook.xml.rels', f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n{rels}</Relationships>')
    z.writestr('xl/styles.xml', '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">\n<fonts count="1"><font><sz val="11"/><color theme="1"/><name val="Calibri"/><family val="2"/></font></fonts>\n<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>\n<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>\n<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>\n<cellXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/></cellXfs>\n<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>\n</styleSheet>')
    # Sheet 1: Summary
    xml = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">\n<sheetData>\n'
    xml += '<row r="1">' + _cell(1,1,'No',True) + _cell(2,1,'Nama',True) + _cell(3,1,'Total Tagihan',True) + _cell(4,1,'Total Dibayar',True) + _cell(5,1,'Sisa',True) + _cell(6,1,'Status',True) + '</row>\n'
    for i, c in enumerate(customers, 1):
        r = i + 1
        xml += f'<row r="{r}">' + _cell(1,r,i) + _cell(2,r,c['name'],True) + _cell(3,r,c['total_tagihan']) + _cell(4,r,c['total_dibayar']) + _cell(5,r,c['sisa']) + _cell(6,r,c['status'],True) + '</row>\n'
    xml += '</sheetData>\n</worksheet>'
    z.writestr('xl/worksheets/sheet1.xml', xml)
    # Sheet 2: Transactions
    xml = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">\n<sheetData>\n'
    xml += '<row r="1">' + _cell(1,1,'No',True) + _cell(2,1,'Nama',True) + _cell(3,1,'Tanggal',True) + _cell(4,1,'Berat',True) + _cell(5,1,'Harga/kg',True) + _cell(6,1,'Total',True) + '</row>\n'
    r, no = 2, 1
    for c in customers:
        for t in c.get('transactions', []):
            xml += f'<row r="{r}">' + _cell(1,r,no) + _cell(2,r,c['name'],True) + _cell(3,r,str(t['trans_date']),True) + _cell(4,r,t['weight_kg']) + _cell(5,r,t['price_per_kg']) + _cell(6,r,t['weight_kg']*t['price_per_kg']) + '</row>\n'
            r += 1; no += 1
    xml += '</sheetData>\n</worksheet>'
    z.writestr('xl/worksheets/sheet2.xml', xml)
    # Sheet 3: Payments
    xml = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">\n<sheetData>\n'
    xml += '<row r="1">' + _cell(1,1,'No',True) + _cell(2,1,'Nama',True) + _cell(3,1,'Tanggal',True) + _cell(4,1,'Nominal',True) + '</row>\n'
    r, no = 2, 1
    for c in customers:
        for p in c.get('payments', []):
            xml += f'<row r="{r}">' + _cell(1,r,no) + _cell(2,r,c['name'],True) + _cell(3,r,str(p['pay_date']),True) + _cell(4,r,p['amount']) + '</row>\n'
            r += 1; no += 1
    xml += '</sheetData>\n</worksheet>'
    z.writestr('xl/worksheets/sheet3.xml', xml)
    # Per-customer sheets
    for idx, c in enumerate(customers):
        sn = idx + 4
        xml = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">\n<sheetData>\n'
        xml += f'<row r="1">' + _cell(1,1,f"NOTA - {c['name']}",True) + '</row>\n'
        xml += f'<row r="3">' + _cell(1,3,'Tanggal',True) + _cell(2,3,'Berat',True) + _cell(3,3,'Harga/kg',True) + _cell(4,3,'Total',True) + _cell(5,3,'Tgl Bayar',True) + _cell(6,3,'Nominal',True) + '</row>\n'
        r = 4
        merged = {}
        for t in c.get('transactions', []):
            merged.setdefault(str(t['trans_date']), {'t': [], 'p': []})['t'].append(t)
        for p in c.get('payments', []):
            merged.setdefault(str(p['pay_date']), {'t': [], 'p': []})['p'].append(p)
        for date in sorted(merged.keys()):
            d = merged[date]
            for i in range(max(len(d['t']), len(d['p']))):
                xml += f'<row r="{r}">'
                if i < len(d['t']):
                    t = d['t'][i]
                    xml += _cell(1,r,str(t['trans_date']),True) + _cell(2,r,t['weight_kg']) + _cell(3,r,t['price_per_kg']) + _cell(4,r,t['weight_kg']*t['price_per_kg'])
                if i < len(d['p']):
                    p = d['p'][i]
                    xml += _cell(5,r,str(p['pay_date']),True) + _cell(6,r,p['amount'])
                xml += '</row>\n'; r += 1
        r += 1
        xml += f'<row r="{r}">' + _cell(4,r,'Total Tagihan:',True) + _cell(6,r,c['total_tagihan']) + '</row>\n'; r += 1
        xml += f'<row r="{r}">' + _cell(4,r,'Total Dibayar:',True) + _cell(6,r,c['total_dibayar']) + '</row>\n'; r += 1
        xml += f'<row r="{r}">' + _cell(4,r,'Sisa:',True) + _cell(6,r,c['sisa']) + '</row>\n'
        xml += '</sheetData>\n</worksheet>'
        z.writestr(f'xl/worksheets/sheet{sn}.xml', xml)
    import re
    sheets = '<sheets>\n<sheet name="Ringkasan" sheetId="1" r:id="rId1"/>\n<sheet name="Transaksi" sheetId="2" r:id="rId2"/>\n<sheet name="Pembayaran" sheetId="3" r:id="rId3"/>\n'
    for i, c in enumerate(customers):
        safe = re.sub(r'[^a-zA-Z0-9 ]', '', c['name'])[:31]
        sheets += f'<sheet name="{escape(safe)}" sheetId="{i+4}" r:id="rId{i+4}"/>\n'
    sheets += '</sheets>'
    z.writestr('xl/workbook.xml', f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">\n{sheets}\n</workbook>')
    z.close()
    buf.seek(0)
    return buf
