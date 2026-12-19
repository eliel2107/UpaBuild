-- shim ASCII para o modulo lua-utf8 (so para teste headless)
local M = {}
for _, k in ipairs{"reverse","gsub","find","sub","match","gmatch","len","lower","upper","rep","byte","format"} do M[k] = string[k] end
function M.next(s, i, dir) i = i + (dir or 1); if i < 1 or i > #s + 1 then return nil end return i end
function M.char(...) return string.char(...) end
return M
