# GPT review70A

Heldout7PASS sau sửa, focused7FAIL đều testmới DeepSeek hiểu sai slot: slot phải bios, không phải tên ngành cơ điện tử/thư điện tử. Không phải lỗi source mới. Yêu cầu sửa đúng expectedslot trong testmới, thay staticreadassert bằng runtime actualstream scenario. Không sửa oldtests/heldout. Helper còn duplicate oldmetadata block sau rawfallback: xóa duplicate khôngđổi precedence mới. Không mở canonical fallback.

Gemini independently đồng thuận metadata trướcraw, caller scopeguards giữ. Whitespace raw==content strict giữ cho tới có edgecase kiểm chứng; không nới binding ngầm.
