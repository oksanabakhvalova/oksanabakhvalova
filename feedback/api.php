<?php
declare(strict_types=1);
require __DIR__.'/bootstrap.php';
header('Content-Type: application/json; charset=utf-8');
function reply(array $result,int $code=200): never { http_response_code($code);echo json_encode($result,JSON_UNESCAPED_UNICODE|JSON_THROW_ON_ERROR);exit; }
try {
    cfg();start_session();
    $method=$_SERVER['REQUEST_METHOD']??'';
    if ($method==='GET') {
        $article=article_slug($_GET['article']??null);
        rate('read',180,60);
        reply(state($article,visitor()));
    }
    if ($method!=='POST') throw new FeedbackError(405,'Недопустимый метод.');
    if (!str_starts_with(strtolower($_SERVER['CONTENT_TYPE']??''),'application/json')) throw new FeedbackError(415,'Неверный формат запроса.');
    $raw=file_get_contents('php://input',false,null,0,16385);
    if ($raw===false||strlen($raw)>16384) throw new FeedbackError(413,'Запрос слишком длинный.');
    $data=json_decode($raw,true,16,JSON_THROW_ON_ERROR);
    if (!is_array($data)) throw new FeedbackError(400,'Неверный запрос.');
    csrf_check($data['csrf']??null);
    $article=article_slug($data['article']??null);
    if (($data['action']??'')==='like') {
        if (!is_bool($data['liked']??null)) throw new FeedbackError(422,'Неверная реакция.');
        rate('like',30,3600);$id=visitor(true);
        if ($data['liked']) query('INSERT INTO okb_reactions (article,visitor) VALUES (?,?) ON DUPLICATE KEY UPDATE visitor=visitor',[$article,$id]);
        else query('DELETE FROM okb_reactions WHERE article=? AND visitor=?',[$article,$id]);
        reply(state($article,$id));
    }
    if (($data['action']??'')==='comment') {
        rate('comment',3,3600);
        if (($data['consent']??null)!==true || ($data['website']??'')!=='') throw new FeedbackError(422,'Проверьте заполнение формы.');
        $name=valid_text($data['name']??null,1,80);
        $email=valid_text($data['email']??null,3,254);
        if (!filter_var($email,FILTER_VALIDATE_EMAIL)) throw new FeedbackError(422,'Укажите корректную электронную почту.');
        $body=valid_text($data['body']??null,3,2000);
        query("INSERT INTO okb_comments (article,display_name,email,body,status,consent_version) VALUES (?,?,?,?,'pending',?)",[$article,$name,$email,$body,cfg()['consent_version']]);
        // Notification is disabled until fixed sender/recipient and test delivery are configured.
        $c=cfg();
        if (($c['notify']??false)===true && filter_var($c['notify_to']??'',FILTER_VALIDATE_EMAIL) && filter_var($c['notify_from']??'',FILTER_VALIDATE_EMAIL)) {
            $ok=@mail($c['notify_to'],'OKB: comment awaiting moderation',OKB_ORIGIN.'/feedback/admin.php','From: '.$c['notify_from']."\r\nContent-Type: text/plain; charset=UTF-8");
            if (!$ok) error_log('OKB feedback: notification delivery call failed');
        }
        reply(['accepted'=>true,'message'=>'Комментарий отправлен на модерацию.'],202);
    }
    throw new FeedbackError(400,'Неизвестное действие.');
} catch (FeedbackError $e) { reply(['error'=>$e->getMessage()],$e->http); }
catch (JsonException $e) { reply(['error'=>'Неверный запрос.'],400); }
catch (Throwable $e) { error_log('OKB feedback API: '.get_class($e));reply(['error'=>'Обсуждения временно недоступны.'],503); }
