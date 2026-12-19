"""Long hover help for every ribbon button, written for people coming
from Microsoft Excel: what the button does, how to use it, and one thing
worth knowing (often how it differs from Excel).

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
from __future__ import annotations

from html import escape

# ribbon label -> (title, what it does, good to know)
TIPS: dict[str, tuple[str, str, str]] = {
    "file": ("File",
        "New, Open, Save, Save As, recent files, import and export "
        "(Excel, CSV), Print, version control and live sharing.",
        "Excel's File tab. Ctrl+N, Ctrl+O and Ctrl+S work everywhere."),
    # ----- quick access -----
    "Save": ("Save",
        "Saves the workbook. The first time, it asks for a name and a "
        "place; after that it saves over the same file.",
        "The native .ksheet format keeps everything: formulas, formats, "
        "charts, equations, notes and Python cells. Use File ▸ Export "
        "for Excel or CSV."),
    "Undo": ("Undo",
        "Reverses your last change — a typed value, a format, a paste, "
        "a sort. Press again to keep stepping back.",
        "Changes made by Claude or another connected assistant are on "
        "the same undo list, so you can undo those too."),
    "Redo": ("Redo",
        "Puts back the change you just undid.", ""),
    "ChatBox (requires API key)": ("Chat box",
        "Opens or hides a chat panel on the right where an AI assistant "
        "can read and edit this workbook for you.",
        "It needs your own API key. To use the Claude app you already "
        "have instead, use Connect to Claude on the Help tab."),
    "Collapse the Ribbon": ("Collapse the Ribbon",
        "Hides the buttons and keeps only the tab names, giving more "
        "room to the grid. Click any tab to bring them back.",
        "Double-clicking a tab name does the same, as in Excel."),
    # ----- clipboard -----
    "Paste": ("Paste",
        "Puts what you copied into the sheet, starting at the selected "
        "cell. Formulas are adjusted to their new position, as in Excel. "
        "The arrow offers Paste Values and Transpose.",
        "Tables copied from Excel or a web page are split into cells "
        "automatically."),
    "Cut": ("Cut",
        "Removes the selected cells' contents and keeps them on the "
        "clipboard so you can paste them somewhere else.", ""),
    "Copy": ("Copy",
        "Copies the selected cells to the clipboard. Paste them here, in "
        "another sheet, or straight into Excel, Word or an e-mail.", ""),
    "Paste Values": ("Paste Values Only",
        "Pastes the results you copied, not the formulas behind them — "
        "so a pasted =A1*2 arrives as the number it showed.",
        "Use it to freeze numbers so they no longer change when the "
        "original cells change."),
    "Transpose": ("Transpose",
        "Flips the selected block: rows become columns and columns "
        "become rows.", ""),
    # ----- font -----
    "font": ("Font",
        "The typeface of the selected cells. Type a name to jump to it.",
        "Fonts are saved with the workbook; another computer without the "
        "font shows a similar one."),
    "size": ("Font Size",
        "Size of the selected cells' text, in points. Pick a size or type "
        "your own, such as 10.5.", ""),
    "Bold": ("Bold",
        "Makes the selected cells' text bold — handy for headers and "
        "totals. Click again to remove it.", ""),
    "Italic": ("Italic",
        "Slants the selected cells' text, e.g. for units, notes or Latin "
        "names.", ""),
    "Underline": ("Underline",
        "Underlines the selected cells' text.", ""),
    "borders": ("Borders",
        "Draws lines around or inside the selected cells: all borders, "
        "outside only, bottom, thick box and more. Choose No Border to "
        "remove them.",
        "Borders print and export to Excel; the grey gridlines do not."),
    "fill": ("Fill Color",
        "Colours the background of the selected cells. Click the bucket "
        "for the last colour used, or the arrow to pick another.",
        "Choose No Fill to go back to plain white cells."),
    "fcolor": ("Font Color",
        "Colours the text of the selected cells. Click the A for the last "
        "colour used, or the arrow to pick another.", ""),
    # ----- alignment -----
    "Align Left": ("Align Left",
        "Lines the text up against the left edge of its cell.",
        "Like Excel, text aligns left and numbers right until you "
        "choose otherwise."),
    "Align Center": ("Center",
        "Centres the content in its cell — common for column headers.",
        ""),
    "Align Right": ("Align Right",
        "Lines the content up against the right edge of its cell, so "
        "numbers of different lengths line up on their last digit.", ""),
    "Wrap Text": ("Wrap Text",
        "Shows long text on several lines inside the cell instead of "
        "letting it run into the next cells. The row grows to fit.", ""),
    "Merge & Center": ("Merge & Center",
        "Joins the selected cells into one large cell and centres its "
        "content — typically for a title over several columns. Click "
        "again on a merged cell to split it. The arrow has Unmerge.",
        "Only the top-left cell's content is kept when merging."),
    # ----- number -----
    "number": ("Number Format",
        "How numbers in the selected columns are shown: General, a fixed "
        "number of decimals, Scientific, Percentage, Currency, Date, "
        "Time or Text.",
        "Only the display changes — formulas still use the exact value."),
    "Percent Style": ("Percent Style",
        "Shows the numbers as percentages: 0.25 becomes 25%.",
        "Type 0.25, not 25, for 25%."),
    "Scientific": ("Scientific",
        "Shows the numbers in scientific notation, such as 6.02E+23 — "
        "best for very large or very small values.", ""),
    "Increase Decimal": ("Increase Decimal",
        "Shows one more digit after the decimal point (up to four).",
        "The stored value never changes, only how many digits are "
        "shown."),
    "Decrease Decimal": ("Decrease Decimal",
        "Shows one fewer digit after the decimal point; the display "
        "rounds, the value stays exact.", ""),
    # ----- styles / cells / editing -----
    "Format as Table": ("Format as Table",
        "Turns the selected range into an Excel table in the style you "
        "pick, or restyles the table you are in.",
        "Right-click a table cell for its Table menu: total row, banded "
        "rows, resize, convert to range."),
    "Cell Styles": ("Format Cells",
        "Opens the Format Cells dialog with every option in one place: "
        "number, alignment, font, border and fill.",
        "Shortcut Ctrl+1, as in Excel."),
    "Insert": ("Insert Cells",
        "Inserts a new row below the selected cell. The arrow inserts a "
        "row above, a column, or a new sheet.", ""),
    "Format": ("Format",
        "Sets the row height or column width exactly, or opens Format "
        "Cells.", ""),
    "AutoSum": ("AutoSum",
        "Starts a =SUM( ) formula in the selected cell — pick the cells "
        "to add, then press Enter. The arrow offers Average, Count, Max "
        "and Min.", "Shortcut Alt+Shift+=."),
    "Sort & Filter": ("Sort & Filter",
        "Sorts the rows of the current column from smallest to largest "
        "(A to Z) or the reverse, or turns on Filter (Ctrl+Shift+L): "
        "drop-down arrows on the header row that sort a column or hide "
        "the rows you untick.",
        "Click a cell in the column to sort by before choosing."),
    "Solver": ("Solver",
        "Finds the input values that make a formula reach its minimum, "
        "maximum or a target value, with optional limits on each input — "
        "Excel's Solver add-in, built in.",
        "Several methods (Powell, SLSQP, evolutionary) and multi-start "
        "for awkward problems."),
    "Curve Fitting": ("Curve Fitting",
        "Fits peaks or any model to the selected X / Y data: Gaussian, "
        "Lorentzian, Voigt, exponentials or your own function, with a "
        "background, a live plot and a fit report.",
        "The fitted components can be written back into the sheet."),
    # ----- insert -----
    "Table": ("Table",
        "Makes the selected data an Excel table (Ctrl+T): a named range "
        "that grows as you type below it, with structured references "
        "such as =SUM(Table1[Sales]) and [@Qty] in formulas.",
        "Macros reach it as ListObjects; it is saved in .xlsx files."),
    "Pivot / Transpose": ("Pivot / Transpose",
        "Flips the selected block so rows become columns and columns "
        "become rows.", "Undo restores the original layout."),
    "Pictures": ("Pictures",
        "Places an image file (PNG, JPEG, SVG…) over the sheet. Drag it to "
        "move it and its corners to resize it.",
        "The picture is stored inside the workbook file."),
    "Shapes": ("Shapes",
        "Draws a shape over the sheet — rectangles, arrows, callouts, "
        "stars, flowchart symbols. Double-click a shape to type in it.", ""),
    "Recommended Charts": ("Insert Chart",
        "Charts the selected columns with the last chart type you used. "
        "The arrow lists every type.",
        "Select X then Y columns (headers included) first. The chart "
        "stays linked: edit a cell and it redraws."),
    "Line": ("Line Chart",
        "Plots the selected Y columns against X as connected lines — for "
        "trends, spectra and time series.", ""),
    "Bar": ("Bar Chart",
        "Compares values across categories as vertical bars.", ""),
    "Pie": ("Pie Chart",
        "Shows how parts make up a whole. Best with fewer than seven "
        "slices.", ""),
    "Scatter": ("Scatter Chart",
        "Plots each X / Y pair as a marker without lines — for "
        "measurements and correlations.",
        "Right-click the chart to add a trendline."),
    "Line+Symbol": ("Line and Markers",
        "Lines through the data with a marker at each point, so you see "
        "both the trend and the measured values.", ""),
    "Histogram": ("Histogram",
        "Counts how many values fall into each range (bin) and shows the "
        "distribution of the selected column.", ""),
    "Box": ("Box Plot",
        "Shows the median, quartiles and outliers of each selected "
        "column side by side.", ""),
    "More": ("More Charts",
        "Step, stem, heatmap, 3-D surface, doughnut and 3-D pie charts, "
        "or a chart from a saved template.", ""),
    "Sparkline": ("Sparklines",
        "Draws a tiny line chart inside a cell for each selected row — a "
        "trend at a glance next to the data. The arrow has single "
        "sparklines and Remove.", ""),
    "Checkbox": ("Checkbox",
        "Puts a tick box in the selected cell. Ticked reads as 1 and "
        "unticked as 0, so formulas can count or test it.", ""),
    "Button": ("Button",
        "Turns the selected cell into a clickable button that writes a "
        "value into another cell and / or re-runs a Python cell.",
        "Modes: toggle, set a value, or pulse."),
    "Dropdown": ("Dropdown",
        "Gives the selected cell a drop-down list of allowed values to "
        "choose from — Excel's data-validation list.", ""),
    "Link": ("Link",
        "Turns the selected cell into a clickable link to a web page, a "
        "file or another cell.", "Shortcut Ctrl+K."),
    "Comment": ("Comment",
        "Adds a comment to the selected cell — a discussion note shown "
        "when you hover the cell's corner marker.",
        "Shortcut Ctrl+Alt+M."),
    "Note": ("Note",
        "Adds a yellow sticky note to the selected cell for a reminder or "
        "explanation.", "Shortcut Shift+F2."),
    "Equation": ("Equation",
        "Places a typeset equation over the sheet: choose a ready-made "
        "one (quadratic formula, Gaussian…) or write your own in the "
        "equation editor.", "Written in LaTeX, shown as real maths."),
    "Symbol": ("Symbol",
        "Inserts a Greek letter, maths sign or unit symbol (α, ±, °, Å, "
        "µ…) into the selected cell.", ""),
    "Emoji": ("Emoji",
        "Inserts an emoji into the selected cell.", ""),
    # ----- page layout / view -----
    "Themes": ("Themes",
        "Changes the colours of the whole window — light, dark and many "
        "tinted themes. The ribbon follows the theme's colour.",
        "Only the window changes; your cells keep their own colours."),
    "Print Setup": ("Print",
        "Opens the Print dialog: printer, paper, orientation, margins, "
        "scaling and a preview of the pages.", "Shortcut Ctrl+P."),
    "Gridlines": ("Gridlines",
        "Shows or hides the light grey lines between cells.",
        "Gridlines are for the screen; add Borders for lines that print."),
    "Headings": ("Headings",
        "Shows or hides the column letters and row numbers.", ""),
    "Bring Forward": ("Bring Forward",
        "Moves the selected chart, picture or shape in front of the one "
        "that covers it.", ""),
    "Send Backward": ("Send Backward",
        "Moves the selected chart, picture or shape behind the one under "
        "it.", ""),
    # Chart Design / Format (shown while a chart is selected)
    "Add Chart Element": ("Add Chart Element",
        "Adds or removes parts of the selected chart: axis titles, the "
        "chart title, major gridlines, the legend (and where it sits) "
        "and a trendline. The Axes entries open the axis properties.",
        "Each change is one step you can undo with Ctrl+Z."),
    "Quick Layout": ("Quick Layout",
        "Applies a ready-made arrangement of title, axis titles, legend "
        "and gridlines in one click; your data, colours and style stay.",
        "Try a layout, then fine-tune with Add Chart Element."),
    "Change Colors": ("Change Colors",
        "Recolours every series of the selected chart from one palette: "
        "Colorful, monochrome green or blue, grey, Viridis or "
        "Matplotlib's own colours.",
        "Trendlines keep their own colour."),
    "Chart Default": ("Chart Style: Default",
        "Plain white chart with all four axis lines and no gridlines.",
        "Styles change the look only; data and labels stay."),
    "Clean": ("Chart Style: Clean",
        "Open frame (no top and right axis lines), grey axes and light "
        "horizontal gridlines: Excel's modern look.", ""),
    "Minimal": ("Chart Style: Minimal",
        "Open frame with short ticks and small labels, no gridlines: for "
        "small charts and dashboards.", ""),
    "Publication": ("Chart Style: Publication",
        "Closed box, ticks pointing inward on all four sides and serif "
        "labels: the usual look of a figure in a scientific journal.",
        "Pair it with Format ▸ Size ▸ Single column for paper figures."),
    "Dark": ("Chart Style: Dark",
        "Dark background, light text and subtle gridlines: for slides "
        "with a dark theme.", ""),
    "Select Data": ("Select Data",
        "Opens the series list: add or remove series, change the "
        "columns a series reads, rename it, restyle it.", ""),
    "Chart Data Series": ("Series",
        "The series the Chart Data buttons change, or All Series.",
        "With All Series and several columns selected, the columns go "
        "to the series in order; one column goes to every series."),
    "Chart Data Header": ("First row is a header",
        "Name each series after the first row of its column "
        "(updates the legend, and tracks edits to that row).", ""),
    "Chart Data Add Series": ("Add Series",
        "Adds one series per column selected in the sheet, with the same "
        "X as the chosen series.", ""),
    "Chart Data Remove": ("Remove Series",
        "Removes the chosen series from the chart.",
        "A chart keeps at least one series."),
    "Chart Data X Range": ("X Range",
        "Plots the chosen series against the column selected in the "
        "sheet.", "X is read on the series' own rows."),
    "Chart Data Y Range": ("Y Range",
        "Makes the selected cells the chosen series' values.",
        "Select the cells, or click the column header for all its "
        "rows."),
    "Chart Data X Error": ("X Error",
        "Draws horizontal error bars whose half-width is read from the "
        "column selected in the sheet, row by row with the series.", ""),
    "Chart Data Y Error": ("Y Error",
        "Draws vertical error bars whose half-height is read from the "
        "column selected in the sheet, row by row with the series.", ""),
    "Chart Data No Errors": ("No Error Bars",
        "Removes the chosen series' X and Y error bars.", ""),
    "Chart Data Label": ("Label",
        "Names the chosen series after the selected cell (one cell per "
        "series with All Series).", ""),
    "Refresh Data": ("Refresh Data",
        "Re-reads the chart's columns from the sheet and redraws it.",
        "Charts already follow edits to their cells; use this after "
        "large pastes or sorts."),
    "Change Chart Type": ("Change Chart Type",
        "Switches every series of the selected chart to another type: "
        "line, scatter, line with markers, bar, step, stem, histogram, "
        "box, heatmap or 3-D surface.", ""),
    "Save as Template": ("Save as Template",
        "Saves the chart's look (labels, axes, legend, general "
        "properties) as a template to reuse on other charts.", ""),
    "Apply Template": ("Apply Template",
        "Restyles the selected chart from a saved template, keeping its "
        "data.", ""),
    "Format Selection": ("Format Selection",
        "Opens the chart's properties: title, fonts, background, layout "
        "and margins, with buttons through to the series and axis pages.",
        ""),
    "Axis…": ("Format Axis",
        "Scale, limits, ticks, tick labels, title and gridlines of each "
        "axis.", ""),
    "Series…": ("Format Series",
        "Line, marker, fill and label of each series.", ""),
    "Legend…": ("Format Legend",
        "Legend text, font, frame, columns and spacing.", ""),
    "Chart Text": ("Add Text",
        "Puts a text label in the middle of the plot; drag it where you "
        "want it.", ""),
    "Chart Arrow": ("Add Arrow",
        "Adds an arrow with optional text, to point at a feature of the "
        "data.", ""),
    "Chart Line": ("Add Line",
        "Adds a horizontal or vertical reference line at a value you "
        "choose.", ""),
    "Chart Manage": ("Manage Annotations",
        "Lists the chart's text, arrows and lines to edit or delete them.",
        ""),
    "Chart Fill": ("Chart Area Fill",
        "Colour behind the whole chart, titles and labels included.", ""),
    "Plot Area Fill": ("Plot Area Fill",
        "Colour behind the plotted data only, inside the axes.", ""),
    "Chart Outline": ("Axis Outline",
        "Colour of the axis lines framing the plot.", ""),
    "Quick Styles": ("Chart Quick Styles",
        "Ready-made looks for the whole chart: Default, Clean, Minimal, "
        "Publication, Dark and more.", "Undo brings the old look back."),
    "Chart Size Presets": ("Chart Size Presets",
        "Common chart sizes: slide, half page, journal column.", ""),
    "Chart Export": ("Export Chart",
        "Saves the selected chart as a PNG, PDF or SVG file.", ""),
    "Export Image": ("Export Image",
        "Saves the selected chart as a PNG, PDF or SVG file.",
        "SVG and PDF stay sharp at any size."),
    "Normal": ("Normal View",
        "The usual working view: the plain grid, with no page outlines. "
        "Each sheet keeps its own view, so switching sheets can switch "
        "views too.",
        "Also in the status bar, the first of the three buttons left of "
        "the zoom slider."),
    "Page Layout": ("Page Layout View",
        "Shows where the printed pages begin and end: grey gutters cut "
        "the grid into sheets of paper sized from Page Layout ▸ Margins, "
        "Orientation and Size (or Page Setup), and the status bar counts "
        "the pages. You can keep typing and formatting as usual.",
        "Change the paper or margins and the pages are redrawn at once."),
    "Page Break Preview": ("Page Break Preview",
        "Shows exactly what will print: the print area (or every used "
        "cell when none is set) stays white, everything else turns grey, "
        "blue dashed lines mark where one page breaks to the next, and "
        "each page is labelled Page 1, Page 2… in the order they print "
        "(down, then over).",
        "Set a print area with Page Layout ▸ Print Area to change what "
        "prints; widen or narrow columns to move the breaks."),
    "Zoom In": ("Zoom In",
        "Makes the cells bigger on screen.", "Shortcut Ctrl+=."),
    "Zoom Out": ("Zoom Out",
        "Makes the cells smaller so you see more of the sheet.",
        "Shortcut Ctrl+-."),
    "100%": ("100%",
        "Returns to the normal zoom.", "Shortcut Ctrl+0."),
    "New Window": ("New Window",
        "Opens a second KherveSheet window, for another workbook side by "
        "side.", "Shortcut Ctrl+Shift+N."),
    # ----- formulas -----
    "Insert Function": ("Insert Function",
        "Opens the function browser: search the ~290 functions by name "
        "or purpose, read what each argument means, and insert it into "
        "the cell.", "Shortcut Shift+F3. Formulas work as in Excel."),
    "Python Cell": ("Python Cell",
        "Makes the selected cell a Python cell (=PY): write a normal "
        "Python script; its last line becomes the cell's value. A list "
        "spills down the column, a matplotlib figure shows as a plot.",
        "ks(\"A1:B10\") reads cells as a NumPy array; ks_set writes "
        "back. numpy, scipy, pandas and matplotlib are ready."),
    # ----- data -----
    "Get Data": ("Get Data",
        "Imports data from a text / CSV file or an Excel workbook into "
        "the sheet.", ""),
    "From Text/CSV": ("From Text/CSV",
        "Imports a comma-, tab- or space-separated text file, as exported "
        "by most instruments.", ""),
    "From Excel": ("From Excel",
        "Opens the sheets of an Excel workbook (.xlsx) with their values, "
        "formulas and formatting.", ""),
    "Sort A to Z": ("Sort Smallest to Largest",
        "Sorts the rows by the current column, smallest (or A) first.",
        "Click a cell in the column to sort by first."),
    "Sort Z to A": ("Sort Largest to Smallest",
        "Sorts the rows by the current column, largest (or Z) first.", ""),
    "Set Column As X / Y": ("Set Column As X / Y",
        "Marks the selected columns as X (horizontal axis) or Y "
        "(plotted values) for charts and fitting.",
        "Charts and Curve Fitting read these marks to know what to plot "
        "against what."),
    "Statistics": ("Statistics",
        "Summarises the selected numbers: count, mean, median, standard "
        "deviation, minimum, maximum and more.",
        "The status bar always shows Average, Count and Sum of the "
        "selection."),
    "Science Tools": ("Science Tools",
        "Signal-processing tools for measured data: normalise, "
        "integrate, differentiate, smooth, FFT, interpolate, find peaks, "
        "subtract a baseline, filter, calibrate, deconvolve and more.",
        ""),
    # ----- review -----
    "Spelling": ("Spelling",
        "Checks the spelling of the text in the sheet and suggests "
        "corrections one by one.", "Shortcut F7."),
    "Check Spelling as You Type": ("Check Spelling as You Type",
        "Underlines misspelled words in red as you type.", ""),
    "New Comment": ("New Comment",
        "Adds a comment to the selected cell for co-authors to read.",
        "Shortcut Ctrl+Alt+M."),
    "New Note": ("New Note",
        "Adds a yellow sticky note to the selected cell.",
        "Shortcut Shift+F2."),
    "History": ("Version History",
        "Lists every saved version of this workbook with what changed, "
        "and lets you compare or restore any of them.",
        "Each save is recorded automatically; save the file once to "
        "start its history."),
    "Push": ("Push",
        "Sends this workbook's version history to its remote copy (for "
        "example a Git server), so it is backed up and shared.",
        "Set the remote first in File ▸ Version Control."),
    "Pull": ("Pull",
        "Fetches versions saved elsewhere from the remote copy.", ""),
    "Share": ("Share",
        "Edit this workbook live with other people: share it on "
        "KherveDOC or on your local network, invite people, or stop "
        "sharing.", "Everyone sees each other's cursor and edits live."),
    # ----- AI / help -----
    "Connect to Claude": ("Connect to Claude",
        "Lets Claude Desktop, Claude Code or another assistant work in "
        "this workbook — read data, write formulas, make charts, fit "
        "curves. No API key: it uses the login you already have.",
        "You choose how much it may change; every change can be undone."),
    "User Guide": ("User Guide",
        "Opens the KherveSheet user guide.", ""),
    "Python Help": ("Python in KherveSheet",
        "How Python cells work, with examples: reading and writing "
        "cells, spilling arrays, plotting with matplotlib.", ""),
    "Examples": ("Examples",
        "Ready-made workbooks and templates to open and learn from — "
        "worked science examples, Python examples and exercises.", ""),
    "Check for Updates": ("Check for Updates",
        "Looks for a newer version of KherveSheet.", ""),
    "About": ("About KherveSheet",
        "Version, licence and credits.", ""),
    # ----- added with the Excel-style ribbon -----
    "Format Painter": ("Format Painter",
        "Copies the look of the selected cell — font, colours, borders, "
        "alignment, number format — so you can stamp it on other cells. "
        "Select a formatted cell, click Format Painter, then select the "
        "cells that should look the same.",
        "Only the format is copied; values and formulas stay as they "
        "are. Ctrl+Z undoes the painting."),
    "Increase Font Size": ("Increase Font Size",
        "Makes the selected cells' text one step larger (8, 9, 10, 11, "
        "12, 14, 16, 18, 20, 24…).",
        "Shortcut Ctrl+Shift+>. Rows grow to fit the bigger text."),
    "Decrease Font Size": ("Decrease Font Size",
        "Makes the selected cells' text one step smaller.",
        "Shortcut Ctrl+Shift+<."),
    "Top Align": ("Top Align",
        "Puts the text at the top of the cell. Useful in tall rows "
        "holding wrapped text.", ""),
    "Middle Align": ("Middle Align",
        "Centres the text between the top and the bottom of the cell.",
        ""),
    "Bottom Align": ("Bottom Align",
        "Puts the text at the bottom of the cell — Excel's default.",
        "Cells with no alignment chosen are bottom aligned, numbers to "
        "the right and text to the left, as in Excel."),
    "Orientation": ("Orientation",
        "Turns the text in the selected cells: Angle Counterclockwise "
        "(45°), Angle Clockwise (−45°), Vertical Text (letters stacked), "
        "Rotate Text Up (90°) or Rotate Text Down (−90°).",
        "Handy for narrow column headers. Pick the same entry again, or "
        "Format Cells ▸ Alignment, to return to horizontal text."),
    "Page Orientation": ("Orientation",
        "Prints the sheet in Portrait (tall) or Landscape (wide) pages.",
        "Landscape fits more columns on a page; the setting is kept for "
        "Print and Print Preview."),
    "Decrease Indent": ("Decrease Indent",
        "Moves the text back towards the cell's edge by one indent "
        "level.", ""),
    "Increase Indent": ("Increase Indent",
        "Moves the text away from the cell's edge by one level (about "
        "three characters). Use it to show sub-items under a heading.",
        "Right-aligned cells are indented from the right edge."),
    "Accounting Number Format": ("Accounting Number Format",
        "Shows numbers as money with the currency symbol, two decimals "
        "and thousands separators; negatives in brackets and zero as a "
        "dash. The arrow picks £, $, € or ¥.",
        "Unlike Currency, Accounting lines the symbols up in a column."),
    "Comma Style": ("Comma Style",
        "Shows numbers with thousands separators and two decimals, e.g. "
        "1,234.50.", "The value itself is not changed, only how it shows."),
    "Conditional Formatting": ("Conditional Formatting",
        "Colours cells by their value: Highlight Cells Rules (greater "
        "than, less than, between, equal to, text that contains, "
        "duplicates), Top/Bottom Rules (top 10, above average…), Data "
        "Bars, Color Scales, Clear Rules and Manage Rules.",
        "The colours follow the values: change a number and its cell is "
        "recoloured at once. Rules are saved with the workbook and can "
        "be undone."),
    "Delete": ("Delete",
        "Deletes the selected cells, rows or columns, or the whole "
        "sheet. The cells below or to the right move to fill the gap.",
        "Formulas that pointed to moved cells are updated."),
    "Find & Select": ("Find & Select",
        "Find (Ctrl+F) searches the sheet for text or numbers; Replace "
        "(Ctrl+H) changes them; Go To (Ctrl+G) jumps to a cell or range "
        "such as B12 or A1:D20.",
        "Replace can be undone in one step with Ctrl+Z."),
    "Fill": ("Fill",
        "Copies the first cell of the selection into the rest: Down "
        "(Ctrl+D), Right (Ctrl+R), Up or Left. Formulas are adjusted as "
        "they are copied.",
        "Dragging the small square at the corner of the selection (the "
        "fill handle) does the same and continues number series."),
    "Margins": ("Margins",
        "Sets the blank border around printed pages: Normal, Wide or "
        "Narrow, or Custom Margins for your own sizes.", ""),
    "Size": ("Paper Size",
        "Chooses the paper the sheet prints on: A4, Letter, A3, Legal…",
        ""),
    "Print Area": ("Print Area",
        "Set Print Area prints only the selected cells; Clear Print Area "
        "prints the whole used sheet again.",
        "The print area is saved with the workbook."),
    "Page Setup": ("Page Setup",
        "Opens the print settings: paper, orientation, margins, scaling, "
        "headers, gridlines and which pages to print.", ""),
    "Recently Used": ("Recently Used",
        "The functions people use most — SUM, AVERAGE, IF, COUNT, MAX, "
        "MIN, VLOOKUP, XLOOKUP, SUMIF, ROUND. Pick one to start it in "
        "the selected cell.", ""),
    "More Functions": ("More Functions",
        "Every other function category: Statistical, Engineering, "
        "Information, Scientific and more.",
        "Insert Function (Shift+F3) searches all ~290 functions by name "
        "or description."),
    "Show Formulas": ("Show Formulas",
        "Shows the formula in each cell instead of its result, so you "
        "can check how the sheet is calculated. Click again to show the "
        "results.", "Shortcut Ctrl+` (the key left of 1)."),
    "Calculate Now": ("Calculate Now",
        "Recalculates every formula in the workbook.",
        "Shortcut F9. KherveSheet recalculates by itself after each "
        "change; use this after editing many cells from Python or to "
        "refresh RAND(), NOW() and TODAY()."),
    "Filter": ("Filter",
        "Adds drop-down arrows to the header row of the table around the "
        "selected cell. Each arrow sorts that column or hides the rows "
        "whose values you untick. Click again to remove the filter.",
        "Shortcut Ctrl+Shift+L. A funnel on an arrow means that column "
        "is filtering; hidden rows are only hidden, never deleted."),
    "Clear": ("Clear",
        "Home tab: clears the selected cells — All, Formats, Contents, "
        "Comments and Notes, or Hyperlinks. Data tab: shows every row "
        "the filter hid, keeping the arrows.", ""),
    "Reapply": ("Reapply",
        "Runs the filter again after values changed, so rows that now "
        "match or no longer match are shown or hidden.", ""),
    "Zoom": ("Zoom",
        "Chooses the magnification of the sheet: 200%, 100%, 75%, 50%, "
        "25% or your own.",
        "The slider at the bottom right does the same; Ctrl + mouse "
        "wheel zooms too."),
    "Zoom to 100%": ("Zoom to 100%",
        "Returns the sheet to its normal size.", ""),
    "Zoom to Selection": ("Zoom to Selection",
        "Zooms so the selected cells fill the window.", ""),
    # ----- title bar -----
    "AutoSave": ("AutoSave",
        "When on, the workbook is saved by itself a few seconds after "
        "each change, so you never lose work.",
        "It needs a file name: switching it on for a new workbook first "
        "asks where to save it. Only .ksheet and .csv files are "
        "autosaved; for Excel files use Save."),
    "Home": ("Home",
        "Start a new workbook, open one, or reopen a recent one.", ""),
    "Undo history": ("Undo list",
        "Your last changes, newest first. Pick one to undo it and every "
        "change after it in one go.", ""),
    "Search": ("Search",
        "Type what you want to do — \"merge\", \"chart\", \"filter\", "
        "\"freeze\" — to find the ribbon command and run it, or the "
        "user guide page that explains it.",
        "Shortcut Alt+Q (Ctrl+Option+Q on a Mac). Results also look "
        "through the text of the user guide."),
    "Comments": ("Comments",
        "Opens the Comments pane: every comment and note in the "
        "workbook, with its cell. Click one to jump to it, or add a new "
        "comment to the selected cell.", ""),
}


# Function-category buttons on the Formulas tab share one tip.
_CATEGORY = ("{name} functions",
             "Lists the {name} functions. Pick one to start it in the "
             "selected cell; hover a name in the list for what it does.",
             "Same names and arguments as Excel.")


def html(title: str, what: str, more: str = "", shortcut: str = "") -> str:
    head = f"<b>{escape(title)}</b>"
    if shortcut:
        head += (f"&nbsp;&nbsp;<span style='color:#777'>"
                 f"({escape(shortcut)})</span>")
    parts = [head, escape(what)]
    if more:
        parts.append(f"<span style='color:#777'>{escape(more)}</span>")
    return ("<p style='white-space:normal; width:300px'>"
            + "<br><br>".join(parts) + "</p>")


def tip_for(key: str, shortcut: str = "", category: bool = False) -> str:
    if key in TIPS:
        return html(*TIPS[key], shortcut=shortcut)
    if category:
        t, w, m = _CATEGORY
        return html(t.format(name=key), w.format(name=key), m)
    return ""


def apply(ribbon) -> None:
    """Give every button and box of the ribbon its long hover help.
    Keys are the button's label, or the `tip_key` property for widgets
    without one (the font box, colour buttons…)."""
    from PyQt5.QtWidgets import QToolButton, QWidget
    from .ribbon import short
    for w in ribbon.findChildren(QWidget):
        key = w.property("tip_key")
        shortcut = ""
        act = w.defaultAction() if isinstance(w, QToolButton) else None
        if not key and act is not None:
            key = act.property("tip_key")
            if key:
                shortcut = act.shortcut().toString()
        if not key and act is not None:
            key = short(act.text()).replace("\n", " ")
            shortcut = act.shortcut().toString()
        if not key:
            continue
        cat = bool(w.property("tip_category")
                   or (act is not None and act.property("tip_category")))
        text = tip_for(key, shortcut, category=cat)
        if not text:
            continue
        # A button copies its action's tooltip whenever the action
        # changes (checked, enabled), so the tip goes on the action.
        (act or w).setToolTip(text)
