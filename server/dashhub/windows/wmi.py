import pythoncom

READ = pythoncom.DISPATCH_METHOD | pythoncom.DISPATCH_PROPERTYGET


# The raw calls behind win32com.client, which keeps 2.4 MB in memory. pythoncom imports it at the first call with an argument,
# so a class is read whole and only a query of a namespace that exists pays for it.
def get(item, name, *args):
    return item.Invoke(item.GetIDsOfNames(name), 0, READ, True, *args)


def rows(path, query=None):
    moniker, _, context = pythoncom.MkParseDisplayName(f"winmgmts:{path}")
    source = moniker.BindToObject(context, None, pythoncom.IID_IDispatch)
    found = get(source, "ExecQuery", query) if query else get(source, "Instances_")
    each = found.Invoke(pythoncom.DISPID_NEWENUM, 0, READ, True).QueryInterface(pythoncom.IID_IEnumVARIANT)
    while row := each.Next(1):
        yield row[0]
