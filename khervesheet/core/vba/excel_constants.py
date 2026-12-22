"""Excel's, Office's and VBA's named constants (xlColumnClustered,
msoFileDialogOpen, vbDirectory …) beyond the everyday ones in
``builtins``.  Without ``Option Explicit`` a constant that is missing
here would silently read as Empty, so the table is wide on purpose.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

_TABLE = """
# Office: gradients and fills
msoGradientHorizontal 1  msoGradientVertical 2  msoGradientDiagonalUp 3
msoGradientDiagonalDown 4  msoGradientFromCorner 5  msoGradientFromTitle 6
msoGradientFromCenter 7
# VBA
vbNormal 0  vbReadOnly 1  vbHidden 2  vbSystem 4  vbVolume 8
vbDirectory 16  vbArchive 32  vbAlias 64
vbHide 0  vbNormalFocus 1  vbMinimizedFocus 2  vbMaximizedFocus 3
vbNormalNoFocus 4  vbMinimizedNoFocus 6
vbModal 1  vbModeless 0  vbFormControlMenu 0  vbFormCode 1
vbAppWindows 2  vbAppTaskManager 3
vbUnicode 64  vbFromUnicode 128  vbWide 4  vbNarrow 8  vbKatakana 16
vbHiragana 32  vbMethod 1  vbGet 2  vbLet 4  vbSet 8
vbDefaultButton4 768  vbMsgBoxHelpButton 16384  vbMsgBoxRight 524288
vbMsgBoxRtlReading 1048576  vbFirstFourDays 2  vbFirstFullWeek 3
vbDataObject 13  vbUserDefinedType 36  vbLongPtr 20
vbKeyBack 8  vbKeyTab 9  vbKeyClear 12  vbKeyReturn 13  vbKeyShift 16
vbKeyControl 17  vbKeyMenu 18  vbKeyPause 19  vbKeyCapital 20
vbKeyEscape 27  vbKeySpace 32  vbKeyPageUp 33  vbKeyPageDown 34
vbKeyEnd 35  vbKeyHome 36  vbKeyLeft 37  vbKeyUp 38  vbKeyRight 39
vbKeyDown 40  vbKeyInsert 45  vbKeyDelete 46  vbKeyNumlock 144
# Microsoft Forms
fmActionCut 0  fmActionCopy 1  fmActionPaste 2  fmActionDragDrop 3
fmAlignmentLeft 0  fmAlignmentRight 1
fmBackStyleTransparent 0  fmBackStyleOpaque 1
fmBorderStyleNone 0  fmBorderStyleSingle 1
fmButtonEffectFlat 0  fmButtonEffectSunken 2
fmButtonLeft 1  fmButtonRight 2  fmButtonMiddle 4
fmCycleAllForms 0  fmCycleCurrentForm 2
fmDragBehaviorDisabled 0  fmDragBehaviorEnabled 1
fmDropButtonStylePlain 0  fmDropButtonStyleArrow 1
fmDropButtonStyleEllipsis 2  fmDropButtonStyleReduce 3
fmEnterFieldBehaviorSelectAll 0  fmEnterFieldBehaviorRecallSelection 1
fmListStylePlain 0  fmListStyleOption 1
fmMatchEntryFirstLetter 0  fmMatchEntryComplete 1  fmMatchEntryNone 2
fmMousePointerDefault 0  fmMousePointerArrow 1  fmMousePointerCross 2
fmMousePointerIBeam 3  fmMousePointerSizeNESW 6  fmMousePointerSizeNS 7
fmMousePointerSizeNWSE 8  fmMousePointerSizeWE 9  fmMousePointerUpArrow 10
fmMousePointerHourglass 11  fmMousePointerNoDrop 12
fmMousePointerAppStarting 13  fmMousePointerHelp 14
fmMousePointerSizeAll 15  fmMousePointerCustom 99
fmMultiSelectSingle 0  fmMultiSelectMulti 1  fmMultiSelectExtended 2
fmOrientationAuto -1  fmOrientationVertical 0  fmOrientationHorizontal 1
fmPictureAlignmentTopLeft 0  fmPictureAlignmentTopRight 1
fmPictureAlignmentCenter 2  fmPictureAlignmentBottomLeft 3
fmPictureAlignmentBottomRight 4
fmPicturePositionLeftTop 0  fmPicturePositionLeftCenter 131073
fmPicturePositionLeftBottom 262146  fmPicturePositionRightTop 131072
fmPicturePositionRightCenter 196610  fmPicturePositionAboveCenter 458753
fmPicturePositionBelowCenter 65543  fmPicturePositionCenter 262148
fmPictureSizeModeClip 0  fmPictureSizeModeStretch 1
fmPictureSizeModeZoom 3
fmScrollBarsNone 0  fmScrollBarsHorizontal 1  fmScrollBarsVertical 2
fmScrollBarsBoth 3
fmShiftMask 1  fmCtrlMask 2  fmAltMask 4
fmShowDropButtonWhenNever 0  fmShowDropButtonWhenFocus 1
fmShowDropButtonWhenAlways 2
fmSpecialEffectFlat 0  fmSpecialEffectRaised 1  fmSpecialEffectSunken 2
fmSpecialEffectEtched 3  fmSpecialEffectBump 6
fmStyleDropDownCombo 0  fmStyleDropDownList 2
fmTabOrientationTop 0  fmTabOrientationBottom 1
fmTabOrientationLeft 2  fmTabOrientationRight 3
fmTabStyleTabs 0  fmTabStyleButtons 1  fmTabStyleNone 2
fmTextAlignLeft 1  fmTextAlignCenter 2  fmTextAlignRight 3
fmZOrderFront 0  fmZOrderBack 1
# files (Scripting)
ForReading 1  ForWriting 2  ForAppending 8
TristateUseDefault -2  TristateTrue -1  TristateFalse 0
BinaryCompare 0  TextCompare 1  DatabaseCompare 2
WindowsFolder 0  SystemFolder 1  TemporaryFolder 2
# Office
msoTrue -1  msoFalse 0  msoCTrue 1  msoTriStateToggle -3
msoTriStateMixed -2
msoFileDialogOpen 1  msoFileDialogSaveAs 2  msoFileDialogFilePicker 3
msoFileDialogFolderPicker 4
msoFileDialogViewList 1  msoFileDialogViewDetails 2
msoFileDialogViewSmallIcons 7  msoFileDialogViewLargeIcons 6
msoFileDialogViewThumbnail 5
msoControlButton 1  msoControlEdit 2  msoControlDropdown 3
msoControlComboBox 4  msoControlPopup 10  msoBarPopup 5
msoBarTop 1  msoBarFloating 4  msoBarLeft 0  msoBarRight 2
msoButtonIcon 1  msoButtonCaption 2  msoButtonIconAndCaption 3
msoTextOrientationHorizontal 1  msoTextOrientationVertical 5
msoShapeRectangle 1  msoShapeRoundedRectangle 5  msoShapeOval 9
msoShapeDiamond 4  msoShapeIsoscelesTriangle 7  msoShapeRightArrow 33
msoShapeLeftArrow 34  msoShapeUpArrow 35  msoShapeDownArrow 36
msoShapeCan 13  msoShapeHexagon 10  msoShape5pointStar 92
msoAutoShape 1  msoCallout 2  msoChart 3  msoComment 4  msoFreeform 5
msoGroup 6  msoFormControl 8  msoLine 9  msoOLEControlObject 12
msoPicture 13  msoTextEffect 15  msoTextBox 17  msoTable 19
msoLineSolid 1  msoLineSquareDot 2  msoLineRoundDot 3  msoLineDash 4
msoLineDashDot 5  msoLineSysDash 10
msoThemeColorDark1 1  msoThemeColorLight1 2  msoThemeColorDark2 3
msoThemeColorLight2 4  msoThemeColorAccent1 5  msoThemeColorAccent2 6
msoThemeColorAccent3 7  msoThemeColorAccent4 8  msoThemeColorAccent5 9
msoThemeColorAccent6 10  msoThemeColorText1 13
msoThemeColorBackground1 14  msoThemeColorText2 15
msoThemeColorBackground2 16
msoBringToFront 0  msoSendToBack 1  msoBringForward 2
msoSendBackward 3  msoAlignLefts 0  msoAlignCenters 1
msoAlignRights 2  msoAlignTops 3  msoAlignMiddles 4  msoAlignBottoms 5
msoScaleFromTopLeft 0  msoScaleFromMiddle 1  msoScaleFromBottomRight 2
msoAutomationSecurityLow 1  msoAutomationSecurityByUI 2
msoAutomationSecurityForceDisable 3
msoElementChartTitleNone 0  msoElementChartTitleCenteredOverlay 1
msoElementChartTitleAboveChart 2
msoElementLegendNone 100  msoElementLegendRight 101
msoElementLegendTop 102  msoElementLegendLeft 103
msoElementLegendBottom 104
msoElementDataLabelNone 200  msoElementDataLabelShow 201
msoElementDataLabelCenter 202  msoElementDataLabelInsideEnd 203
msoElementDataLabelInsideBase 204  msoElementDataLabelOutSideEnd 205
msoElementPrimaryCategoryAxisTitleNone 300
msoElementPrimaryCategoryAxisTitleAdjacentToAxis 301
msoElementPrimaryCategoryAxisTitleBelowAxis 302
msoElementPrimaryCategoryAxisTitleRotated 303
msoElementPrimaryCategoryAxisTitleVertical 304
msoElementPrimaryCategoryAxisTitleHorizontal 305
msoElementPrimaryValueAxisTitleNone 306
msoElementPrimaryValueAxisTitleAdjacentToAxis 307
msoElementPrimaryValueAxisTitleBelowAxis 308
msoElementPrimaryValueAxisTitleRotated 309
msoElementPrimaryValueAxisTitleVertical 310
msoElementPrimaryValueAxisTitleHorizontal 311
msoElementPrimaryValueGridLinesNone 328
msoElementPrimaryValueGridLinesMinor 329
msoElementPrimaryValueGridLinesMajor 330
msoElementPrimaryCategoryGridLinesNone 332
msoElementPrimaryCategoryGridLinesMinor 333
msoElementPrimaryCategoryGridLinesMajor 334
# Excel: chart types
xlColumnClustered 51  xlColumnStacked 52  xlColumnStacked100 53
xl3DColumnClustered 54  xl3DColumnStacked 55  xl3DColumn -4100
xlBarClustered 57  xlBarStacked 58  xlBarStacked100 59
xl3DBarClustered 60  xlLine 4  xlLineStacked 63  xlLineStacked100 64
xlLineMarkers 65  xlLineMarkersStacked 66  xl3DLine -4101
xlPie 5  xlPieExploded 69  xl3DPie -4102  xlPieOfPie 68  xlBarOfPie 71
xlXYScatter -4169  xlXYScatterSmooth 72
xlXYScatterSmoothNoMarkers 73  xlXYScatterLines 74
xlXYScatterLinesNoMarkers 75  xlArea 1  xlAreaStacked 76
xlAreaStacked100 77  xl3DArea -4098  xlDoughnut -4120
xlDoughnutExploded 80  xlRadar -4151  xlRadarMarkers 81
xlRadarFilled 82  xlSurface 83  xlBubble 15  xlBubble3DEffect 87
xlStockHLC 88  xlStockOHLC 89  xlHistogram 118  xlPareto 122
xlBoxwhisker 121  xlTreemap 117  xlWaterfall 119
# Excel: chart parts
xlCategory 1  xlValue 2  xlSeriesAxis 3  xlPrimary 1  xlSecondary 2
xlRows 1  xlColumns 2  xlLocationAsNewSheet 1  xlLocationAsObject 2
xlLocationAutomatic 3  xlCategoryScale 2  xlTimeScale 3
xlAutomaticScale -4105  xlScaleLinear -4132  xlScaleLogarithmic -4133
xlLinear -4132  xlLogarithmic -4133  xlPolynomial 3
xlExponential 5  xlPower 4  xlMovingAvg 6
xlLegendPositionBottom -4107  xlLegendPositionCorner 2
xlLegendPositionLeft -4131  xlLegendPositionRight -4152
xlLegendPositionTop -4160
xlMarkerStyleNone -4142  xlMarkerStyleAutomatic -4105
xlMarkerStyleCircle 8  xlMarkerStyleDiamond 2  xlMarkerStyleSquare 1
xlMarkerStyleTriangle 3  xlMarkerStyleX -4168  xlMarkerStylePlus 9
xlMarkerStyleStar 5  xlMarkerStyleDash -4115  xlMarkerStyleDot -4118
xlTickLabelPositionNone -4142  xlTickLabelPositionLow -4134
xlTickLabelPositionHigh -4127  xlTickLabelPositionNextToAxis 4
xlTickMarkNone -4142  xlTickMarkInside 2  xlTickMarkOutside 3
xlTickMarkCross 4  xlTickLabelOrientationAutomatic -4105
xlTickLabelOrientationHorizontal -4128
xlTickLabelOrientationUpward -4171
xlTickLabelOrientationDownward -4170
xlLabelPositionAbove 0  xlLabelPositionBelow 1
xlLabelPositionOutsideEnd 2  xlLabelPositionInsideEnd 3
xlLabelPositionInsideBase 4  xlLabelPositionBestFit 5
xlLabelPositionCenter -4108  xlLabelPositionLeft -4131
xlLabelPositionRight -4152
xlDataLabelsShowNone -4142  xlDataLabelsShowValue 2
xlDataLabelsShowPercent 3  xlDataLabelsShowLabel 4
xlDataLabelsShowLabelAndPercent 5
xlDataLabel 0  xlChartArea 2  xlSeries 3  xlChartTitle 4  xlWalls 5
xlCorners 6  xlDataTable 7  xlTrendline 8  xlErrorBars 9
xlXErrorBars 10  xlYErrorBars 11  xlLegendEntry 12  xlLegendKey 13
xlShape 14  xlMajorGridlines 15  xlMinorGridlines 16  xlAxisTitle 17
xlUpBars 18  xlPlotArea 19  xlDownBars 20  xlAxis 21
xlSeriesLines 22  xlFloor 23  xlLegend 24  xlHiLoLines 25
xlDropLines 26  xlRadarAxisLabels 27  xlNothing 28
xlChart -4109  xlFreeFloating 3  xlMove 2  xlMoveAndSize 1
# Excel: cells
xlHAlignCenter -4108  xlHAlignLeft -4131  xlHAlignRight -4152
xlHAlignGeneral 1  xlHAlignJustify -4130  xlHAlignFill 5
xlHAlignCenterAcrossSelection 7  xlHAlignDistributed -4117
xlVAlignTop -4160  xlVAlignCenter -4108  xlVAlignBottom -4107
xlVAlignJustify -4130  xlVAlignDistributed -4117
xlVertical -4166  xlHorizontal -4128  xlUpward -4171  xlDownward -4170
xlContext -5002  xlLTR -5003  xlRTL -5004
xlDashDot 4  xlDashDotDot 5  xlSlantDashDot 13
xlPatternNone -4142  xlPatternSolid 1  xlPatternAutomatic -4105
xlGray8 18  xlGray16 17  xlGray25 -4124  xlGray50 -4125
xlGray75 -4126  xlLightUp 14  xlLightDown 13  xlLightHorizontal 11
xlLightVertical 12  xlPatternLinearGradient 4000
xlUnderlineStyleSingleAccounting 4  xlUnderlineStyleDoubleAccounting 5
xlThemeColorDark2 3  xlThemeColorLight2 4  xlThemeColorAccent1 5
xlThemeColorAccent2 6  xlThemeColorAccent3 7  xlThemeColorAccent4 8
xlThemeColorAccent5 9  xlThemeColorAccent6 10
xlThemeColorHyperlink 11  xlThemeColorFollowedHyperlink 12
xlSortNormal 0  xlSortTextAsNumbers 1  xlSortOnCellColor 1
xlSortOnFontColor 2  xlSortOnIcon 3  xlLeftToRight 2
xlSortRows 2  xlSortColumns 1  xlPinYin 1  xlStroke 2
xlCellTypeComments -4144  xlCellTypeAllValidation -4174
xlCellTypeSameValidation -4175  xlCellTypeAllFormatConditions -4172
xlCellTypeSameFormatConditions -4173
xlBlanks 4  xlConstants 2  xlLastCell 11  xlVisible 12
xlPasteAllExceptBorders 7  xlPasteAllUsingSourceTheme 13
xlPasteComments -4144  xlPasteValidation 6
xlPasteFormulasAndNumberFormats 11
xlPasteAllMergingConditionalFormats 14
xlPasteSpecialOperationAdd 2  xlPasteSpecialOperationSubtract 3
xlPasteSpecialOperationMultiply 4  xlPasteSpecialOperationDivide 5
xlAdd 2  xlSubtract 3  xlMultiply 4  xlDivide 5
xlFillFormats 3  xlFillValues 4  xlFillDays 5  xlFillWeekdays 6
xlFillMonths 7  xlFillYears 8  xlLinearTrend 9  xlGrowthTrend 10
xlFlashFill 11  xlDataSeriesLinear -4132  xlDay 1  xlMonth 3
xlWeekday 2  xlYear 4  xlGrowth 2  xlChronological 3
# Excel: filters, validation, conditional formats
xlAnd 1  xlOr 2  xlTop10Items 3  xlBottom10Items 4  xlTop10Percent 5
xlBottom10Percent 6  xlFilterValues 7  xlFilterCellColor 8
xlFilterFontColor 9  xlFilterIcon 10  xlFilterDynamic 11
xlFilterInPlace 1  xlFilterCopy 2
xlValidateInputOnly 0  xlValidateWholeNumber 1  xlValidateDecimal 2
xlValidateList 3  xlValidateDate 4  xlValidateTime 5
xlValidateTextLength 6  xlValidateCustom 7
xlValidAlertStop 1  xlValidAlertWarning 2  xlValidAlertInformation 3
xlNotBetween 2  xlNotEqual 4  xlGreaterEqual 7  xlLessEqual 8
xlColorScale 3  xlDatabar 4  xlTop10 5  xlIconSets 6
xlUniqueValues 8  xlTextString 9  xlBlanksCondition 10
xlTimePeriod 11  xlAboveAverageCondition 12  xlNoBlanksCondition 13
xlErrorsCondition 16  xlNoErrorsCondition 17
xlContains 0  xlDoesNotContain 1  xlBeginsWith 2  xlEndsWith 3
xlAboveAverage 0  xlBelowAverage 1  xlEqualAboveAverage 2
xlEqualBelowAverage 3  xlUnique 0  xlDuplicate 1
xlTop10Top 1  xlTop10Bottom 0
xlConditionValueNone -1  xlConditionValueNumber 0
xlConditionValueLowestValue 1  xlConditionValueHighestValue 2
xlConditionValuePercent 3  xlConditionValueFormula 4
xlConditionValuePercentile 5  xlConditionValueAutomaticMin 6
xlConditionValueAutomaticMax 7
xlDataBarFillSolid 0  xlDataBarFillGradient 1
# Excel: files, windows, application
xlExcel8 56  xlExcel12 50  xlWorkbookDefault 51  xlOpenXMLAddIn 55
xlOpenXMLTemplate 54  xlOpenXMLTemplateMacroEnabled 53
xlCSVUTF8 62  xlCSVMSDOS 24  xlCSVWindows 23  xlText -4158
xlTextWindows 20  xlTextMSDOS 21  xlUnicodeText 42
xlCurrentPlatformText -4158  xlHtml 44  xlTemplate 17  xlAddIn 18
xlHtmlStatic 0  xlTypePDF 0  xlTypeXPS 1  xlQualityStandard 0
xlQualityMinimum 1  xlSourceSheet 1  xlSourceRange 4
xlSourceWorkbook 0  xlExclusive 3  xlNoChange 1  xlShared 2
xlLocalSessionChanges 2  xlOtherSessionChanges 3  xlUserResolution 1
xlUpdateLinksNever 2  xlUpdateLinksAlways 3
xlUpdateLinksUserSetting 1  xlExcelLinks 1  xlLinkTypeExcelLinks 1
xlDelimited 1  xlFixedWidth 2  xlDoubleQuote 1  xlSingleQuote 2
xlTextQualifierDoubleQuote 1  xlTextQualifierSingleQuote 2
xlTextQualifierNone -4142  xlGeneralFormat 1  xlTextFormat 2
xlMDYFormat 3  xlDMYFormat 4  xlYMDFormat 5  xlSkipColumn 9
xlWindows 2  xlMSDOS 3  xlMacintosh 1
xlWBATWorksheet -4167  xlWBATChart -4109
xlNormalView 1  xlPageBreakPreview 2  xlPageLayoutView 3
xlPortrait 1  xlLandscape 2  xlPaperA4 9  xlPaperA3 8  xlPaperA5 11
xlPaperLetter 1  xlPaperLegal 5  xlDownThenOver 1  xlOverThenDown 2
xlPrintNoComments -4142  xlPrintErrorsDisplayed 0
xlPageBreakManual -4135  xlPageBreakAutomatic -4105
xlPageBreakNone -4142
xlDisabled 0  xlInterrupt 1  xlErrorHandler 2
xlCalculating 1  xlPending 2  xlDone 0  xlCopy 1  xlCut 2
xlNoRestrictions 0  xlUnlockedCells 1  xlNoSelection -4142
xlOn 1  xlOff -4146  xlMixed 2  xlHidden 0
xlScreen 1  xlPrinter 2  xlPicture -4147  xlBitmap 2
xlCommentIndicatorOnly -1  xlCommentAndIndicator 1  xlNoIndicator 0
xlCountryCode 1  xlCountrySetting 2  xlDecimalSeparator 3
xlThousandsSeparator 4  xlListSeparator 5  xlDateSeparator 17
xlTimeSeparator 18  xlCurrencyCode 25  xlDateOrder 32
xlDialogOpen 1  xlDialogSaveAs 5  xlDialogPrint 8
xlDialogPrintPreview 222  xlDialogFormatNumber 42
xlWhole 1  xlExternal 2  xlConsolidation 3  xlPivotTable -4148
xlRowField 1  xlColumnField 2  xlPageField 3  xlDataField 4
xlSum -4157  xlCount -4112  xlCountNums -4113  xlAverage -4106
xlMax -4136  xlMin -4139  xlProduct -4149  xlStDev -4155
xlStDevP -4156  xlVar -4164  xlVarP -4165
xlInsertDeleteCells 1  xlOverwriteCells 0  xlInsertEntireRows 2
xlSparkLine 1  xlSparkColumn 2  xlSparkColumnStacked100 3
xlErrBlocked 2047  xlErrCalc 2050  xlErrSpill 2045  xlErrField 2049
xlButtonControl 0  xlCheckBox 1  xlDropDown 2  xlEditBox 3
xlGroupBox 4  xlLabel 5  xlListBox 6  xlOptionButton 7
xlScrollBar 8  xlSpinner 9
xlSummaryAbove 0  xlSummaryBelow 1  xlSummaryOnLeft -4131
xlSummaryOnRight -4152  xlExcel4MacroSheet 3
"""


def _parse(text) -> dict:
    out = {}
    for line in text.splitlines():
        if line.startswith("#"):
            continue
        parts = line.split()
        out.update((n.lower(), int(v)) for n, v in
                   zip(parts[::2], parts[1::2]))
    return out


CONSTANTS = _parse(_TABLE)
# VBA's own run-time error names, and an empty line pair often used.
CONSTANTS.update({"vbnullbyte": 0})
