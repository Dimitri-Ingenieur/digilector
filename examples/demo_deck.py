#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 The digilector authors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Build a small demo deck (demo.pptx) with speaker notes to try digilector.

    python3 examples/demo_deck.py
    TTS=dummy MAP=lexical digilector demo.pptx      # dry run, no GPU needed

Covers bullets, a picture, a table, a scaled group with markers, a hidden slide and a slide
without notes.
"""
import subprocess

from pptx import Presentation
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

FIG = 'demo_figure.png'


def font():
    try:
        return subprocess.run(['fc-match', '-f', '%{file}', 'sans:bold'], capture_output=True,
                              text=True).stdout.strip()
    except OSError:
        return ''


def make_figure():
    vf = ('drawbox=x=60:y=100:w=200:h=400:color=0x455A64:t=fill,'
          'drawbox=x=300:y=100:w=40:h=400:color=0xB0BEC5:t=fill,'
          'drawbox=x=380:y=100:w=200:h=400:color=0xEF6C00:t=fill')
    if font():
        vf += (f",drawtext=fontfile='{font()}':text='Anode':x=95:y=530:fontsize=36:fontcolor=black"
               f",drawtext=fontfile='{font()}':text='Cathode':x=395:y=530:fontsize=36:fontcolor=black")
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'lavfi', '-i', 'color=c=white:s=800x600',
                    '-vf', vf, '-frames:v', '1', FIG], check=True)


def main():
    make_figure()
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)

    s = prs.slides.add_slide(prs.slide_layouts[0])
    s.shapes.title.text = 'Lithium-Ion Batteries'
    s.placeholders[1].text = 'Basics – Energy Storage Lecture'
    s.notes_slide.notes_text_frame.text = (
        "Welcome to today's lecture on lithium-ion batteries. "
        'We will look at how a cell is built and at some typical figures.')

    s = prs.slides.add_slide(prs.slide_layouts[1])
    s.shapes.title.text = 'How a Cell Is Built'
    body = s.placeholders[1]
    body.left, body.top, body.width, body.height = Inches(0.6), Inches(1.6), Inches(6.6), Inches(5.2)
    items = ['Anode made of graphite', 'Cathode made of a lithium metal oxide, e.g. NMC or LFP',
             'Separator isolates the electrodes electrically',
             'Electrolyte conducts the lithium ions between the electrodes']
    body.text_frame.text = items[0]
    for t in items[1:]:
        body.text_frame.add_paragraph().text = t
    pic = s.shapes.add_picture(FIG, Inches(7.6), Inches(1.8), width=Inches(5.2))
    pic._element.find('.//' + qn('p:cNvPr')).set('descr', 'Schematic of a lithium-ion cell')
    s.notes_slide.notes_text_frame.text = (
        'A cell consists of four main components. '
        'The anode is usually made of graphite, which stores the lithium during charging. '
        'The cathode is a lithium metal oxide, for example NMC or lithium iron phosphate. '
        'Between them sits the separator, which isolates the two electrodes electrically.\n'
        'The electrolyte allows the lithium ions to move between the electrodes. '
        'On the right you see a schematic sketch of the cell.')

    s = prs.slides.add_slide(prs.slide_layouts[5])
    s.shapes.title.text = 'Typical Figures'
    rows = [('Parameter', 'Value'), ('Energy density', '250 Wh/kg'), ('Cycle life', 'approx. 1500 cycles'),
            ('Nominal voltage', '3.7 V')]
    tbl = s.shapes.add_table(4, 2, Inches(2), Inches(2), Inches(9), Inches(3)).table
    for r, (a, b) in enumerate(rows):
        tbl.cell(r, 0).text, tbl.cell(r, 1).text = a, b
    s.notes_slide.notes_text_frame.text = (
        'Finally, some typical figures. '
        'The energy density is around 250 watt-hours per kilogram today. '
        'Good cells reach about 1500 cycles before the capacity drops noticeably. '
        'The nominal voltage is 3.7 volts.')

    s = prs.slides.add_slide(prs.slide_layouts[5])
    s.shapes.title.text = 'Charging and Discharging'
    grp = s.shapes.add_group_shape()
    for i, t in enumerate(['Charging: Li ions move to the anode', 'Discharging: Li ions move to the cathode']):
        b = grp.shapes.add_shape(1, Inches(1 + i * 6), Inches(2.5), Inches(5), Inches(2))
        b.text_frame.text = t
        b.text_frame.paragraphs[0].runs[0].font.size = Pt(24)
    xfrm = grp._element.grpSpPr.find(qn('a:xfrm'))          # scale + move the group
    off, ext = xfrm.find(qn('a:off')), xfrm.find(qn('a:ext'))
    cx, cy = int(ext.get('cx')), int(ext.get('cy'))
    off.set('x', str(Inches(1.5)))
    off.set('y', str(Inches(2.2)))
    ext.set('cx', str(int(cx * 0.8)))
    ext.set('cy', str(int(cy * 0.8)))
    s.notes_slide.notes_text_frame.text = (
        '[[Charging]] When charging, the lithium ions move from the cathode to the anode. '
        '[[Discharging]] When discharging, it is exactly the other way round, and current flows through '
        'the load. [[-]] That covers the basics.')

    s = prs.slides.add_slide(prs.slide_layouts[5])
    s.shapes.title.text = 'Hidden Slide'
    s._element.set('show', '0')
    s.notes_slide.notes_text_frame.text = 'This slide is hidden and must not appear in the video.'

    s = prs.slides.add_slide(prs.slide_layouts[5])
    s.shapes.title.text = 'Questions?'

    prs.save('demo.pptx')
    print('demo.pptx written')


if __name__ == '__main__':
    main()
