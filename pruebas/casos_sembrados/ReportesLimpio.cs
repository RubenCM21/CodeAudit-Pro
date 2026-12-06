using System;
using System.Collections.Generic;

public interface IVentasServicio
{
    IReadOnlyList<Venta> Listar(int mes);
}

public class ReportesController
{
    private readonly IVentasServicio _servicio;

    public ReportesController(IVentasServicio servicio)
    {
        _servicio = servicio ?? throw new ArgumentNullException(nameof(servicio));
    }

    public IReadOnlyList<Venta> Exportar(int mes)
    {
        if (mes < 1 || mes > 12)
        {
            throw new ArgumentOutOfRangeException(nameof(mes));
        }
        return _servicio.Listar(mes);
    }
}
