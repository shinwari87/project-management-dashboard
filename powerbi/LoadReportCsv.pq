// Create a blank query named LoadReportCsv. Disable its load.
// Each table query supplies an explicit schema. Missing expected columns fail.
(fileName as text, columnTypes as list) as table =>
let
    Folder = Text.TrimEnd(ReportsFolder, {"\", "/"}),
    Source = Csv.Document(
        File.Contents(Folder & "/" & fileName),
        [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]
    ),
    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    Nulls = Table.ReplaceValue(
        Headers, "", null, Replacer.ReplaceValue, Table.ColumnNames(Headers)
    ),
    Typed = Table.TransformColumnTypes(Nulls, columnTypes, "en-US")
in
    Typed
