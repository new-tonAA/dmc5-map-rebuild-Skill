#include <windows.h>
#include <atlbase.h>
#include <dia2.h>
#include <cvconst.h>
#include <fstream>
#include <iostream>
#include <string>

std::string Utf8(const std::wstring& value)
{
    int size = WideCharToMultiByte(CP_UTF8, 0, value.c_str(), static_cast<int>(value.size()), nullptr, 0, nullptr, nullptr);
    std::string result(size, '\0');
    WideCharToMultiByte(CP_UTF8, 0, value.c_str(), static_cast<int>(value.size()), result.data(), size, nullptr, nullptr);
    return result;
}

std::wstring SymbolName(IDiaSymbol* symbol)
{
    CComBSTR name;
    symbol->get_name(&name);
    return name ? std::wstring(name, name.Length()) : std::wstring();
}

std::string Quoted(const std::wstring& value)
{
    std::string result = "\"";
    for (char character : Utf8(value))
    {
        if (character == '\\' || character == '"') result += '\\';
        if (character == '\n') result += "\\n";
        else if (character == '\r') result += "\\r";
        else result += character;
    }
    return result + "\"";
}

void WriteType(std::ostream& output, IDiaSymbol* symbol, int depth)
{
    if (!symbol || depth > 8) { output << "null"; return; }
    DWORD tag = 0, base = 0, count = 0;
    ULONGLONG length = 0;
    symbol->get_symTag(&tag);
    symbol->get_baseType(&base);
    symbol->get_length(&length);
    symbol->get_count(&count);
    output << "{\"name\":" << Quoted(SymbolName(symbol)) << ",\"tag\":" << tag
           << ",\"base\":" << base << ",\"length\":" << length << ",\"count\":" << count;
    if (tag == SymTagPointerType || tag == SymTagArrayType || tag == SymTagTypedef)
    {
        CComPtr<IDiaSymbol> child;
        if (SUCCEEDED(symbol->get_type(&child)) && child)
        {
            output << ",\"target\":";
            WriteType(output, child, depth + 1);
        }
    }
    output << "}";
}

void WriteChildren(std::ostream& output, IDiaSymbol* symbol)
{
    CComPtr<IDiaEnumSymbols> children;
    output << "[";
    bool first = true;
    if (SUCCEEDED(symbol->findChildren(SymTagNull, nullptr, nsNone, &children)) && children)
    {
        CComPtr<IDiaSymbol> child;
        ULONG fetched = 0;
        while (children->Next(1, &child, &fetched) == S_OK && fetched)
        {
            DWORD tag = 0, kind = 0, rva = 0;
            LONG offset = 0;
            child->get_symTag(&tag);
            if (tag == SymTagData || tag == SymTagBaseClass)
            {
                child->get_dataKind(&kind);
                child->get_offset(&offset);
                child->get_relativeVirtualAddress(&rva);
                if (!first) output << ",";
                first = false;
                output << "{\"name\":" << Quoted(SymbolName(child)) << ",\"tag\":" << tag
                       << ",\"kind\":" << kind << ",\"offset\":" << offset << ",\"rva\":" << rva << ",\"type\":";
                CComPtr<IDiaSymbol> type;
                child->get_type(&type);
                WriteType(output, type, 0);
                VARIANT value;
                VariantInit(&value);
                if (SUCCEEDED(child->get_value(&value)))
                {
                    if (value.vt == VT_I4) output << ",\"value\":" << value.lVal;
                    if (value.vt == VT_UI4) output << ",\"value\":" << value.ulVal;
                    if (value.vt == VT_I1) output << ",\"value\":" << static_cast<int>(value.cVal);
                    if (value.vt == VT_UI1) output << ",\"value\":" << static_cast<unsigned>(value.bVal);
                    if (value.vt == VT_I2) output << ",\"value\":" << value.iVal;
                    if (value.vt == VT_UI2) output << ",\"value\":" << value.uiVal;
                    if (value.vt == VT_I8) output << ",\"value\":" << value.llVal;
                    if (value.vt == VT_UI8) output << ",\"value\":" << value.ullVal;
                }
                VariantClear(&value);
                output << "}";
            }
            child.Release();
        }
    }
    output << "]";
}

int wmain(int argc, wchar_t** argv)
{
    if (argc < 4) return 2;
    CoInitializeEx(nullptr, COINIT_MULTITHREADED);
    HMODULE library = LoadLibraryW(argv[3]);
    if (!library) return 3;
    auto getFactory = reinterpret_cast<HRESULT(STDAPICALLTYPE*)(REFCLSID, REFIID, LPVOID*)>(GetProcAddress(library, "DllGetClassObject"));
    CComPtr<IClassFactory> factory;
    HRESULT status = getFactory(__uuidof(DiaSource), IID_IClassFactory, reinterpret_cast<void**>(&factory));
    if (FAILED(status)) return 4;
    CComPtr<IDiaDataSource> source;
    status = factory->CreateInstance(nullptr, __uuidof(IDiaDataSource), reinterpret_cast<void**>(&source));
    if (FAILED(status)) return 5;
    status = source->loadDataFromPdb(argv[1]);
    if (FAILED(status)) { std::cerr << "loadDataFromPdb failed " << std::hex << status << "\n"; return 6; }
    CComPtr<IDiaSession> session;
    source->openSession(&session);
    CComPtr<IDiaSymbol> global;
    session->get_globalScope(&global);
    std::ofstream output(argv[2], std::ios::binary);
    output << "[";
    bool first = true;
    for (DWORD tag : {SymTagUDT, SymTagEnum, SymTagPublicSymbol})
    {
        CComPtr<IDiaEnumSymbols> symbols;
        global->findChildren(static_cast<enum SymTagEnum>(tag), nullptr, nsNone, &symbols);
        CComPtr<IDiaSymbol> symbol;
        ULONG fetched = 0;
        while (symbols && symbols->Next(1, &symbol, &fetched) == S_OK && fetched)
        {
            auto name = SymbolName(symbol);
            bool selected = name.find(L"Vergil") != std::wstring::npos || name.find(L"GuaMayCry") != std::wstring::npos
                || name.find(L"UECodeGen_Private::F") == 0 || name == L"USkeleton" || name == L"UAnimSequence"
                || name == L"UObject" || name == L"UDataAsset";
            if (name.find(L"Z_Construct_") == 0 && name.find(L"_Statics") != std::wstring::npos) selected = true;
            if (tag == SymTagPublicSymbol)
                selected = name.find(L"Z_Construct_U") != std::wstring::npos && name.find(L"NewStructOps") == std::wstring::npos;
            if (selected && name.find(L"<") == std::wstring::npos)
            {
                if (!first) output << ",\n";
                first = false;
                ULONGLONG length = 0;
                DWORD rva = 0;
                symbol->get_length(&length);
                symbol->get_relativeVirtualAddress(&rva);
                output << "{\"name\":" << Quoted(name) << ",\"tag\":" << tag << ",\"length\":" << length << ",\"rva\":" << rva << ",\"children\":";
                WriteChildren(output, symbol);
                output << "}";
            }
            symbol.Release();
        }
    }
    output << "]\n";
    return 0;
}
