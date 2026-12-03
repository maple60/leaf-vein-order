-- Filter for building the English and Japanese sites from the same qmd files.
--
-- * A heading's {anchor="settings-guide"} becomes its id (in both languages), so
--   other pages can link to the same name in either language. Writing
--   {#settings-guide} would give the English and Japanese headings the same id,
--   and Pandoc warns "Duplicate identifier" while reading the file.
--
-- On the Japanese site (lang: ja), use title-ja, subtitle-ja, and description-ja
-- from the front matter as the title and so on, if they are given.

function Header(el)
  local anchor = el.attributes.anchor
  if anchor ~= nil then
    el.identifier = anchor
    el.attributes.anchor = nil
  end
  return el
end

function Meta(meta)
  if meta.lang == nil or pandoc.utils.stringify(meta.lang) ~= "ja" then
    return meta
  end
  for _, field in ipairs({ "title", "subtitle", "description" }) do
    if meta[field .. "-ja"] ~= nil then
      meta[field] = meta[field .. "-ja"]
    end
  end
  return meta
end
