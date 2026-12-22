function y = fls_root(x, p)
%FLS_ROOT  Amplitude to the power 1/p with the phase unchanged.
a = abs(x);
y = complex(zeros(size(x)));
ok = a > 1e-30;
y(ok) = x(ok) .* a(ok).^(1 / p - 1);
end
