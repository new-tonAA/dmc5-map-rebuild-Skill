#include <windows.h>
#include <atlbase.h>
#include <dia2.h>
#include <cvconst.h>
#include <fstream>
#include <string>

std::string Text(const std::wstring& Value)
{
    int Size = WideCharToMultiByte(CP_UTF8, 0, Value.data(), static_cast<int>(Value.size()), nullptr, 0, nullptr, nullptr);
    std::string Result(Size, '\0');
    WideCharToMultiByte(CP_UTF8, 0, Value.data(), static_cast<int>(Value.size()), Result.data(), Size, nullptr, nullptr);
    return Result;
}

std::string Quote(const std::wstring& Value)
{
    std::string Result = "\"";
    for (char Character : Text(Value))
    {
        if (Character == '\\' || Character == '"') Result += '\\';
        Result += Character;
    }
    return Result + "\"";
}

std::wstring Name(IDiaSymbol* Symbol)
{
    CComBSTR Value;
    Symbol->get_name(&Value);
    return Value ? std::wstring(Value, Value.Length()) : std::wstring();
}

int wmain(int Count, wchar_t** Arguments)
{
    if (Count != 4) return 2;
    CoInitializeEx(nullptr, COINIT_MULTITHREADED);
    if (Count < 4) return 2;
    HMODULE Library = LoadLibraryW(Arguments[3]);
    if (!Library) return 3;
    auto FactoryFunction = reinterpret_cast<HRESULT(STDAPICALLTYPE*)(REFCLSID, REFIID, LPVOID*)>(GetProcAddress(Library, "DllGetClassObject"));
    CComPtr<IClassFactory> Factory;
    FactoryFunction(__uuidof(DiaSource), IID_IClassFactory, reinterpret_cast<void**>(&Factory));
    CComPtr<IDiaDataSource> Source;
    Factory->CreateInstance(nullptr, __uuidof(IDiaDataSource), reinterpret_cast<void**>(&Source));
    if (FAILED(Source->loadDataFromPdb(Arguments[1]))) return 4;
    CComPtr<IDiaSession> Session;
    Source->openSession(&Session);
    CComPtr<IDiaSymbol> Global;
    Session->get_globalScope(&Global);
    std::ofstream Output(Arguments[2], std::ios::binary);
    Output << "[";
    bool First = true;
    for (DWORD Tag : {SymTagUDT, SymTagPublicSymbol})
    {
        CComPtr<IDiaEnumSymbols> Symbols;
        Global->findChildren(static_cast<enum SymTagEnum>(Tag), nullptr, nsNone, &Symbols);
        CComPtr<IDiaSymbol> Symbol;
        ULONG Fetched = 0;
        while (Symbols && Symbols->Next(1, &Symbol, &Fetched) == S_OK && Fetched)
        {
            std::wstring SymbolName = Name(Symbol);
            const bool GameSymbol = SymbolName.find(L"Vergil") != std::wstring::npos || SymbolName.find(L"GuaMayCry") != std::wstring::npos
                || SymbolName.find(L"MyProject") != std::wstring::npos;
            const bool SecondarySymbol = SymbolName.find(L"Cloth") != std::wstring::npos || SymbolName.find(L"Coat") != std::wstring::npos
                || SymbolName.find(L"Secondary") != std::wstring::npos || SymbolName.find(L"Spring") != std::wstring::npos
                || SymbolName.find(L"Physics") != std::wstring::npos || SymbolName.find(L"Dynamics") != std::wstring::npos;
            if (GameSymbol && SecondarySymbol)
            {
                DWORD Rva = 0;
                ULONGLONG Length = 0;
                Symbol->get_relativeVirtualAddress(&Rva);
                Symbol->get_length(&Length);
                CComPtr<IDiaSymbol> Function;
                if (Tag == SymTagPublicSymbol && Rva && SUCCEEDED(Session->findSymbolByRVA(Rva, SymTagFunction, &Function)) && Function)
                    Function->get_length(&Length);
                if (!First) Output << ",\n";
                First = false;
                CComBSTR Undecorated;
                Symbol->get_undecoratedName(&Undecorated);
                Output << "{\"name\":" << Quote(SymbolName) << ",\"undecorated\":" << Quote(Undecorated ? std::wstring(Undecorated, Undecorated.Length()) : SymbolName)
                       << ",\"tag\":" << Tag << ",\"rva\":" << Rva << ",\"length\":" << Length << ",\"members\":[";
                if (Tag == SymTagUDT)
                {
                    CComPtr<IDiaEnumSymbols> Members;
                    Symbol->findChildren(SymTagData, nullptr, nsNone, &Members);
                    CComPtr<IDiaSymbol> Member;
                    bool FirstMember = true;
                    while (Members && Members->Next(1, &Member, &Fetched) == S_OK && Fetched)
                    {
                        LONG Offset = 0;
                        Member->get_offset(&Offset);
                        if (!FirstMember) Output << ",";
                        FirstMember = false;
                        Output << "{\"name\":" << Quote(Name(Member)) << ",\"offset\":" << Offset << "}";
                        Member.Release();
                    }
                }
                Output << "]}";
            }
            Symbol.Release();
        }
    }
    Output << "]\n";
    return 0;
}
